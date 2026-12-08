#!/bin/bash
# Explore flooder count / window for the SIGTERM-under-flood test (scratch trees only).
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs/v3-explore
mkdir -p $L
one() {  # label tree n flooders window settle [props]
    local label=$1 tree=$2 n=$3 fl=$4 win=$5 settle=$6 props=${7-} fail=0 el=""
    for i in $(seq 1 $n); do
        XFLOODERS=$fl XWINDOW=$win XSETTLE=$settle QRX_SCOPE_PROPS="$props" timeout 120 $I/scripts/qrx-pytest.sh $tree -q -s -k flooded qrexec/tests/socket/agent.py > $L/$label-$i.txt 2>&1 || fail=$((fail+1))
        el="$el $(grep -oE "ELAPSED [0-9.]+" $L/$label-$i.txt | cut -d" " -f2)"
    done
    echo "$label: $fail of $n failed; elapsed s:$el"
}
export -f one 2>/dev/null
one cur-16-1.0-s0.5 $S/ft-current 20 16 1.0 0.5
one cur-16-1.0-s1.0 $S/ft-current 20 16 1.0 1.0
one cur-8-1.0-s1.0 $S/ft-current 20 8 1.0 1.0
one cur-24-1.0-s1.0 $S/ft-current 20 24 1.0 1.0
echo EXPLORE-CUR-DONE
