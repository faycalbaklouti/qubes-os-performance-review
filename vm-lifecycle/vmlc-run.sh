#!/bin/bash
# usage: vmlc-run.sh start|shutdown|cmd VM TAG ["command for cmd mode"]
# Read-only instrumentation: /proc pid walker + 0.2 s `xl list` poll + journal.
set -u
ACT=$1 VM=$2 TAG=$3 CMD=${4:-}
D=/tmp/vmlc; OUT=$D/$TAG
rm -f "$OUT".*
python3 $D/pidwalk.py "$OUT.procs" 400 4 &
PW=$!
QP=
if [ -n "${QPING:-}" ]; then
  python3 $D/qping.py "$OUT.qping" 400 0.02 &
  QP=$!
fi
(
  while [ ! -e "$OUT.procs.stop" ]; do
    xl list > "$OUT.xltmp" 2>/dev/null
    st=absent
    while read -r n id mem vc state rest; do
      [ "$n" = "$VM" ] && st="$id $state"
    done < "$OUT.xltmp"
    echo "$EPOCHREALTIME $st"
    sleep 0.2
  done
) > "$OUT.xl" 2>&1 &
XP=$!
sleep 0.6
SINCE=$(date '+%Y-%m-%d %H:%M:%S')
sleep 0.4
T0=$EPOCHREALTIME
case "$ACT" in
  start) qvm-start "$VM"; RC=$? ;;
  shutdown) qvm-shutdown --wait "$VM"; RC=$? ;;
  cmd) bash -c "$CMD"; RC=$? ;;
esac
T1=$EPOCHREALTIME
echo "act=$ACT vm=$VM rc=$RC t0=$T0 t1=$T1 elapsed=$(python3 -c "print(round($T1-$T0,3))") poller_pid=$XP walker_pid=$PW" > "$OUT.summary"
sleep 1.5
touch "$OUT.procs.stop"
[ -n "$QP" ] && touch "$OUT.qping.stop"
wait $PW $XP $QP
rm -f "$OUT.xltmp"
journalctl -u qubesd -u libvirtd -u qubes-qmemman -u virtxend -u virtlogd --since "$SINCE" -o short-unix --no-pager > "$OUT.journal" 2>&1
cat "$OUT.summary"
