#!/bin/bash
# Round 3 model runs with Fable's round-2 harness and my capped-steps case.
# Trees are exported to /dev/shm and removed afterwards; only the qmmadv2-* dirs these
# runs create are removed.
set -u
RUN=/srv/qubes-lab/runs/perf-broad-20261208
REPO=$RUN/qmemman-fix/qubes-core-admin
ADV=$RUN/verify-qmemman-fix-fable-r2/adv
SIM=$RUN/qmemman-fix/sim
R=$RUN/qmemman-fix/results/round3
T=/dev/shm/qmm3/trees
ls -d /dev/shm/qmmadv* 2>/dev/null | sort > /dev/shm/qmm3/adv-before.txt || true
rm -rf $T && mkdir -p $T
for spec in base:origin/main v1:qmemman-fix-v1 r2final:qmemman-fix-r2 r2series:qmemman-series-r2 \
            r3final:perf/qmemman-churn r3series:perf/qmemman-series \
            r3final43:perf/qmemman-churn-r4.3 r3series43:perf/qmemman-series-r4.3; do
    name=${spec%%:*} ref=${spec#*:}
    mkdir -p $T/$name && git -C $REPO archive $ref qubes | tar -x -C $T/$name
done

# G: bypass abuse, 6 modes x 6 seeds
for tree in base r2final r3final r3series; do
    for mode in none counter osc-only counter+osc toggle sawtooth; do
        for seed in 1 2 3 4 5 6; do echo "$tree $mode $seed"; done
    done
done | xargs -P 24 -L 1 sh -c 'cd '$ADV' && QTREE='$T'/$0 python3 adv_g_counter.py $1 $2' > $R/adv_g_counter.unsorted 2>&1
grep -v '^libvirt:' $R/adv_g_counter.unsorted | sort -k1,1 -k2,2 -k4,4n > $R/adv_g_counter.txt && rm $R/adv_g_counter.unsorted

# H (flag / unknown domains / failed hypercall) and K (first mem_set, huge meminfo)
for tree in r2final r3final r3final43; do (cd $ADV && QTREE=$T/$tree python3 adv_h_unknown.py 2>&1 | grep -v '^libvirt:'); done > $R/adv_h_unknown.txt
for tree in base r2series r3series r3series43; do (cd $ADV && QTREE=$T/$tree python3 adv_k_misc.py 2>&1 | grep -v '^libvirt:'); done > $R/adv_k_misc.txt
# round-1 reproducers (timer start failure, flag polling, avail file)
for tree in v1 r3final r3series r3final43 r3series43; do
    for s in adv_a_timerfail.py adv_b_flagpoll.py adv_f_avail.py; do
        (cd $ADV && QTREE=$T/$tree timeout 300 python3 $s 2>&1 | grep -v "^libvirt:" | tail -3 | sed "s|^|[$tree] $s: |")
    done
done > $R/adv_round1_reproducers.txt
# Gemini's capped-target case
for tree in base r2final r3final r3series; do QTREE=$T/$tree python3 $SIM/adv_capped_steps.py 2>&1 | grep -v '^libvirt:'; done > $R/adv_capped_steps.txt

# real threads, real clock
for tree in v1 r2final r3final r3series r3final43 r3series43; do
    echo "== $tree"
    (cd $SIM && PYTHONPATH=$T/$tree timeout 120 python3 timer_realthread.py 2> /dev/shm/qmm3/rt-$tree.err) || true
    echo "   stderr: $(grep -c "Deferred balance failed" /dev/shm/qmm3/rt-$tree.err) x 'Deferred balance failed' logged, $(grep -c "Exception in thread" /dev/shm/qmm3/rt-$tree.err) x unhandled 'Exception in thread'"
done > $R/timer-realthread.txt 2>&1

ls -d /dev/shm/qmmadv* 2>/dev/null | sort > /dev/shm/qmm3/adv-after.txt || true
comm -13 /dev/shm/qmm3/adv-before.txt /dev/shm/qmm3/adv-after.txt > /dev/shm/qmm3/adv-mine.txt
echo "qmmadv dirs created by these runs: $(wc -l < /dev/shm/qmm3/adv-mine.txt)"
