#!/bin/bash
# vm-idle v3: the SIGTERM-under-flood test on several trees, repeated, also with a
# CPU quota and under coverage (like ./run-tests). Each run is a fresh pytest.
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs/v3b-flood
mkdir -p $L
K="sigterm_while_trigger_socket_is_flooded"
F=qrexec/tests/socket/agent.py
run() {  # label tree runs [scope props] [coverage]
    local label=$1 tree=$2 n=$3 props=${4-} cov=${5-}
    local pass=0 fail=0
    for i in $(seq 1 $n); do
        QRX_COVERAGE="$cov" QRX_SCOPE_PROPS="$props" timeout 120 \
            $I/scripts/qrx-pytest.sh $tree -q -k $K $F > $L/$label-$i.txt 2>&1
        if [ $? -eq 0 ]; then pass=$((pass+1)); else fail=$((fail+1)); fi
    done
    echo "$label: $pass passed, $fail failed (of $n)"
}
for t in ft-current:$S/ft-current ft-upstream:$S/ft-upstream fixed:$I/qubes-core-qrexec \
         ft-r43-current:$S/ft-r43-current ft-r43-upstream:$S/ft-r43-upstream r43-fixed:$S/qrx-r43-branch; do
    $I/scripts/qrx-run-tests.sh ${t#*:} -q -k $K $F > $L/build-${t%%:*}.txt 2>&1
    echo "build+first run ${t%%:*}: rc=$?"
done
run main-current $S/ft-current 10
run main-current-coverage $S/ft-current 5 "" 1
run main-upstream $S/ft-upstream 3
run main-fixed $I/qubes-core-qrexec 10
run main-fixed-coverage $I/qubes-core-qrexec 5 "" 1
run main-fixed-cpu100 $I/qubes-core-qrexec 5 "-p CPUQuota=100%"
run main-fixed-cpu200 $I/qubes-core-qrexec 5 "-p CPUQuota=200%"
run main-current-cpu100 $S/ft-current 3 "-p CPUQuota=100%"
run r43-current $S/ft-r43-current 5
run r43-upstream $S/ft-r43-upstream 2
run r43-fixed $S/qrx-r43-branch 5
run r43-fixed-cpu100 $S/qrx-r43-branch 3 "-p CPUQuota=100%"
echo FLOOD-DONE
