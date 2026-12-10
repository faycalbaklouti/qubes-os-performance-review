#!/bin/bash
# usage: wincheck.sh QUBE stock|patched OUTDIR
# Functional check in the qube's real GUI session: every window kind the notes list is created in the
# qube with the given driver; dom0 then reports the pixels it really displays for each window of the
# qube (the lab's d0check.py), takes screenshots, and the qube reports which pixmaps are grant-backed and
# any window-dump errors (the lab's qstate.sh). The terminal window is also resized from dom0.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
QUBE=$1
VARIANT=$2
OUT=$3
require_throwaway "$QUBE"
x_session
mkdir -p "$OUT"
chown "$XUSER" "$OUT"
echo "WINCHECK qube=$QUBE variant=$VARIANT start=$(date -u +%FT%TZ)"
qrun "$QUBE" "$QQ/swap-driver.sh $VARIANT"
qrun "$QUBE" "$QQ/clients.sh start"
if command -v xdotool > /dev/null; then
    wid=$(xrun xdotool search --name 'perf2bm-wc-term' 2> /dev/null | head -1 || true)
    if [ -n "$wid" ]; then
        xrun xdotool windowsize "$wid" 800 500
        sleep 5
        echo "RESIZE dom0 window $wid (perf2bm-wc-term) resized to 800x500 from dom0"
    else
        echo "RESIZE skipped: perf2bm-wc-term not found in dom0"
    fi
else
    echo "RESIZE skipped: xdotool not installed in dom0"
fi
if has_xlib; then
    # the VISIBLE line of the dom0-resized terminal is what analyze.py judges for that row
    { xrun python3 "$D0/d0check.py" "$QUBE"; xrun python3 "$D0/d0visible.py" "$QUBE" perf2bm-wc-term || true; } |
        tee "$OUT/d0check-$VARIANT.txt"
    xrun python3 "$D0/d0shot.py" "$QUBE" "$OUT/shots-$VARIANT"
elif command -v xfce4-screenshooter > /dev/null; then
    echo "D0CHECK unavailable: python3-xlib missing in dom0 (no pixel comparison)"
    xrun xfce4-screenshooter -f -s "$OUT/screen-$VARIANT.png"
    echo "SHOT $OUT/screen-$VARIANT.png (xfce4-screenshooter)"
elif command -v xwd > /dev/null; then
    echo "D0CHECK unavailable: python3-xlib missing in dom0 (no pixel comparison)"
    xrun xwd -root -silent -out "$OUT/screen-$VARIANT.xwd"
    echo "SHOT $OUT/screen-$VARIANT.xwd (xwd)"
else
    echo "D0CHECK unavailable and SHOT none: neither python3-xlib, xfce4-screenshooter nor xwd in dom0"
fi
qrun "$QUBE" "bash $QQ/qstate.sh" | tee "$OUT/qstate-$VARIANT.txt"
qrun "$QUBE" "$QQ/clients.sh stop"
echo "WINCHECK-END variant=$VARIANT end=$(date -u +%FT%TZ)"
