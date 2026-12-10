#!/bin/bash
# usage: run-ab.sh e2e|private QUBE WORKLOADS PAIRS SECONDS WARMUP [AB|BA]
# Interleaved windows: for each workload, PAIRS pairs of (stock, patched) in ABAB order (BA: patched first).
set -euo pipefail
. "$(dirname "$0")/lib.sh"
MODE=$1
QUBE=$2
WORKLOADS=$3
PAIRS=$4
DUR=$5
WARMUP=$6
ORDER=${7:-AB}
require_throwaway "$QUBE"
echo $$ > "$D0/out/run-ab-$MODE.pid"
case $ORDER in
    AB) first=stock second=patched ;;
    BA) first=patched second=stock ;;
    *) die "order must be AB or BA" ;;
esac
echo "RUN mode=$MODE qube=$QUBE workloads=$WORKLOADS pairs=$PAIRS seconds=$DUR warmup=$WARMUP order=$first,$second start=$(date -u +%FT%TZ)"
for wl in ${WORKLOADS//,/ }; do
    for pair in $(seq 1 "$PAIRS"); do
        for v in $first $second; do
            tag=$MODE-$wl-$pair-$v
            if ! bash "$D0/window.sh" "$MODE" "$QUBE" "$v" "$wl" "$DUR" "$WARMUP" "$tag"; then
                echo "WINDOW-FAILED tag=$tag"
            fi
        done
    done
done
echo "AB-DONE mode=$MODE end=$(date -u +%FT%TZ)"
