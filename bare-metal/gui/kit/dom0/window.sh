#!/bin/bash
# usage: window.sh e2e|private QUBE stock|patched|installed WORKLOAD SECONDS WARMUP TAG
# One measurement window. e2e: swap the driver of the qube's real GUI session, run the workload shown in
# dom0, measure the qube's Xorg (and dom0's Xorg and the qube's qubes-guid over the same seconds), then
# check that the window shows content in dom0. private: the lab method on a private Xorg :1 in the qube.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
MODE=$1
QUBE=$2
VARIANT=$3
WL=$4
DUR=$5
WARMUP=$6
TAG=$7
require_throwaway "$QUBE"
echo "WINDOW mode=$MODE workload=$WL variant=$VARIANT tag=$TAG start=$(date -u +%FT%TZ)"
case $MODE in
    private)
        qrun "$QUBE" "$QQ/private-window.sh $VARIANT $WL $DUR $WARMUP"
        ;;
    e2e)
        x_session
        qrun "$QUBE" "$QQ/swap-driver.sh $VARIANT"
        qrun "$QUBE" "$QQ/workload.sh start $WL :0"
        sleep "$WARMUP"
        tmp=$(mktemp "$D0/out/d0proc.XXXXXX")
        python3 "$D0/d0proc.py" "$DUR" "dom0-Xorg=$(pgrep -o -x Xorg || true)" "qubes-guid=$(guid_pid "$QUBE" || true)" > "$tmp" &
        sampler=$!
        qrun "$QUBE" "$QQ/measure.sh :0 $DUR $VARIANT $WL :0"
        wait "$sampler"
        cat "$tmp"
        rm -f "$tmp"
        if [ "$WL" = idle ]; then
            :
        elif has_xlib; then
            xrun python3 "$D0/d0visible.py" "$QUBE" "perf2bm-$WL" || true
        else
            echo "VISIBLE unchecked: python3-xlib missing in dom0"
        fi
        qrun "$QUBE" "$QQ/workload.sh stop $WL :0"
        ;;
    *) die "unknown mode $MODE" ;;
esac
echo "END tag=$TAG end=$(date -u +%FT%TZ)"
