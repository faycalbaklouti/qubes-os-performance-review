#!/bin/bash
# vm-idle v3: final verification of qrexec commit (main + release4.3) after the
# sigpending fixup. Everything runs in systemd user scopes (MemoryMax=4G, no swap).
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
R=$I/qubes-core-qrexec
L=$I/logs
T=$I/scripts/qrx-run-tests.sh
FL=$L/v3-flood
mkdir -p $FL
K="sigterm_while_trigger_socket_is_flooded"
F=qrexec/tests/socket/agent.py

flood() {  # label tree runs [scope props] [coverage]
    local label=$1 tree=$2 n=$3 props=${4-} cov=${5-} pass=0 fail=0
    for i in $(seq 1 $n); do
        QRX_COVERAGE="$cov" QRX_SCOPE_PROPS="$props" timeout 120 \
            $I/scripts/qrx-pytest.sh $tree -q -k $K $F > $FL/$label-$i.txt 2>&1
        if [ $? -eq 0 ]; then pass=$((pass+1)); else fail=$((fail+1)); fi
    done
    echo "flood $label: $pass passed, $fail failed (of $n)"
}

# 1. trees for the flood test: v2 commit and upstream, both with the final tests
for spec in ft-current:0614400:perf/vm-idle ft-upstream:origin/main:perf/vm-idle \
            ft-r43-current:12c32b7:r43-check/vm-idle ft-r43-upstream:origin/release4.3:r43-check/vm-idle; do
    IFS=: read -r w base tests <<< "$spec"
    git -C $R worktree remove --force $S/$w 2>/dev/null
    git -C $R worktree add -q --detach $S/$w $base
    git -C $R show $tests:$F > $S/$w/$F
done
git -C $R worktree remove --force $S/qrx-r43-branch 2>/dev/null
git -C $R worktree add -q --detach $S/qrx-r43-branch r43-check/vm-idle
for t in ft-current:$S/ft-current ft-upstream:$S/ft-upstream fixed:$R \
         ft-r43-current:$S/ft-r43-current ft-r43-upstream:$S/ft-r43-upstream r43-fixed:$S/qrx-r43-branch; do
    $T ${t#*:} -q -k $K $F > $FL/build-${t%%:*}.txt 2>&1
    echo "flood build+first run ${t%%:*}: rc=$?"
done
flood main-v2 $S/ft-current 20
flood main-v2-coverage $S/ft-current 5 "" 1
flood main-upstream $S/ft-upstream 5
flood main-fixed $R 20
flood main-fixed-coverage $R 5 "" 1
flood main-fixed-cpu200 $R 5 "-p CPUQuota=200%"
flood main-fixed-cpu100 $R 10 "-p CPUQuota=100%"
flood main-fixed-cpu50 $R 5 "-p CPUQuota=50%"
flood main-v2-cpu100 $S/ft-current 5 "-p CPUQuota=100%"
flood r43-v2 $S/ft-r43-current 10
flood r43-upstream $S/ft-r43-upstream 3
flood r43-fixed $S/qrx-r43-branch 10
flood r43-fixed-cpu100 $S/qrx-r43-branch 5 "-p CPUQuota=100%"

# 2. child signal state (user and root) and committed tests on five trees
$I/scripts/qrx-childstate.sh setup
$I/scripts/qrx-childstate.sh run cs-upstream cs-wakeup-only cs-branch cs-r43 cs-r43-branch

# 3. full suites
for w in fs-upstream:origin/main fs-r43:origin/release4.3; do
    git -C $R worktree remove --force $S/${w%%:*} 2>/dev/null
    git -C $R worktree add -q --detach $S/${w%%:*} ${w#*:}
done
for t in fs-upstream:$S/fs-upstream branch:$R fs-r43:$S/fs-r43 r43-branch:$S/qrx-r43-branch; do
    n=${t%%:*}; d=${t#*:}
    timeout 1800 $T $d > $L/v3-fullsuite-$n.txt 2>&1
    echo "fullsuite $n rc=$?"
    grep -oE "^qrexec/tests/[^ ]+ (PASSED|FAILED|ERROR|SKIPPED)" $L/v3-fullsuite-$n.txt | sort > $L/v3-fullsuite-$n.outcomes
done

# 4. timing checks on the branch (not committed tests)
cp $I/scripts/test_vmidle_extra.py $S/cs-branch/qrexec/tests/socket/
$T $S/cs-branch -v -s -k "idle_ctxsw or sigterm_idle_random or pending_trigger or timeout_precision or staggered or reaped" \
    qrexec/tests/socket/test_vmidle_extra.py > $L/v3-cs-branch-timing.txt 2>&1
echo "timing rc=$?"
echo V3-FINAL-DONE
