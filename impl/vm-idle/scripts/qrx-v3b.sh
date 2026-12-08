#!/bin/bash
# vm-idle v3 (after the exit-status check in the flood test): re-run what the
# test change can affect. The C code is unchanged since the v3-final run.
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
R=$I/qubes-core-qrexec
L=$I/logs
T=$I/scripts/qrx-run-tests.sh
FL=$L/v3c-flood
mkdir -p $FL
K="sigterm_while_trigger_socket_is_flooded"
F=qrexec/tests/socket/agent.py
NEW="no_wakeups_when_idle or sigterm_not_blocked or flooded"

flood() {  # label tree runs [scope props]
    local label=$1 tree=$2 n=$3 props=${4-} pass=0 fail=0
    for i in $(seq 1 $n); do
        QRX_SCOPE_PROPS="$props" timeout 120 $I/scripts/qrx-pytest.sh $tree -q -k $K $F > $FL/$label-$i.txt 2>&1
        if [ $? -eq 0 ]; then pass=$((pass+1)); else fail=$((fail+1)); fi
    done
    echo "flood $label: $pass passed, $fail failed (of $n)"
}

git -C $R worktree remove --force $S/qrx-r43-branch 2>/dev/null
git -C $R worktree add -q --detach $S/qrx-r43-branch r43-check/vm-idle
for w in ft-current ft-upstream cs-upstream cs-wakeup-only cs-branch; do
    git -C $R show perf/vm-idle:$F > $S/$w/$F
done
for w in ft-r43-current ft-r43-upstream cs-r43 cs-r43-branch; do
    git -C $R show r43-check/vm-idle:$F > $S/$w/$F
done

# committed tests, five trees (each run rebuilds the tree)
for w in cs-upstream cs-wakeup-only cs-branch cs-r43 cs-r43-branch; do
    $T $S/$w -v -k "$NEW" $F > $L/v3c-$w-committed.txt 2>&1
    echo "committed $w rc=$?"
done

# flood test repeats (ft-* trees are still built)
flood main-v2 $S/ft-current 10
flood main-upstream $S/ft-upstream 3
flood main-fixed $S/cs-branch 10
flood main-fixed-cpu100 $S/cs-branch 5 "-p CPUQuota=100%"
flood main-fixed-cpu50 $S/cs-branch 3 "-p CPUQuota=50%"
flood r43-v2 $S/ft-r43-current 5
flood r43-fixed $S/cs-r43-branch 5
flood r43-fixed-cpu100 $S/cs-r43-branch 3 "-p CPUQuota=100%"

# full suites of the two branches (the upstream baselines are unchanged)
for t in branch:$R r43-branch:$S/qrx-r43-branch; do
    n=${t%%:*}; d=${t#*:}
    timeout 1800 $T $d > $L/v3c-fullsuite-$n.txt 2>&1
    echo "fullsuite $n rc=$?"
    grep -oE "^qrexec/tests/[^ ]+ (PASSED|FAILED|ERROR|SKIPPED)" $L/v3c-fullsuite-$n.txt | sort > $L/v3c-fullsuite-$n.outcomes
done
echo V3C-DONE
