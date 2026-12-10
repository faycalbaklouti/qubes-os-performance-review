#!/bin/bash
# usage: ab.sh QUBE PAIRS ORDER LOADS OUTDIR
#   ORDER: alt (stock first in odd pairs, patched first in even pairs), AB or BA
#   LOADS: comma list of idle, motion, motionfast, keys, term
# Interleaved A/B of the stock and patched qubes-guid rebuilds. For every pair and arm: start QUBE fresh (gui
# feature off, so no stock daemon), launch the arm (launch.sh), open the counting window, and run each load in its
# own measurement window with counters before and after (counters.py in dom0; agent.sh irq and the window's own
# counts in the qube). Then shut the qube down with its windows open and keep that arm's guid log.
# One JSON line per window goes to OUTDIR/ab.jsonl (abline.py), a readable log to stdout.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
PAIRS=$2
ORDER=$3
LOADS=$4
OUT=$5
IDLE_S=${IDLE_S:-30}
MOTION_N=${MOTION_N:-3000}
MOTION_RATE=${MOTION_RATE:-100}
FAST_N=${FAST_N:-3000}
FAST_RATE=${FAST_RATE:-1000}
KEYS_N=${KEYS_N:-500}
KEYS_RATE=${KEYS_RATE:-25}
TERM_S=${TERM_S:-30}
SETTLE_S=${SETTLE_S:-2}
require_throwaway "$QUBE"
[[ $ORDER =~ ^(alt|AB|BA)$ ]] || die "ORDER must be alt, AB or BA"
mkdir -p "$OUT"
x_session
echo $$ > "$OUT/ab.pid"
trap 'rm -f "$OUT/ab.pid"' EXIT
log "AB qube=$QUBE pairs=$PAIRS order=$ORDER loads=$LOADS idle=${IDLE_S}s motion=${MOTION_N}@${MOTION_RATE}/s fast=${FAST_N}@${FAST_RATE}/s keys=${KEYS_N}@${KEYS_RATE}/s term=${TERM_S}s settle=${SETTLE_S}s"

window() {
    local pair=$1 arm=$2 load=$3 tag=$4 title=perf2bm-guid-$4 w=$OUT/w-$4-$3
    xrun python3 "$D0/xq.py" park > /dev/null
    case $load in
        term)
            qrun "$QUBE" "$QQ/apps.sh term start" > /dev/null
            sleep 5
            ;;
        keys) xrun python3 "$D0/xq.py" activate "$QUBE" "$title" > /dev/null || log "WARNING: could not focus $title; the keys window records focused=0" ;;
    esac
    sleep 1
    python3 "$D0/counters.py" "$PID" "${IRQS// /,}" before > "$w.d0b"
    qrun "$QUBE" "$QQ/agent.sh irq; $QQ/apps.sh evstate $tag" > "$w.qb"
    case $load in
        idle)
            sleep "$IDLE_S"
            echo "SENT idle count=0 seconds=$IDLE_S" > "$w.sent"
            ;;
        motion) xrun python3 "$D0/xq.py" motion "$QUBE" "$title" "$MOTION_N" "$MOTION_RATE" > "$w.sent" ;;
        motionfast) xrun python3 "$D0/xq.py" motion "$QUBE" "$title" "$FAST_N" "$FAST_RATE" > "$w.sent" ;;
        keys) xrun python3 "$D0/xq.py" keys "$QUBE" "$title" "$KEYS_N" "$KEYS_RATE" a > "$w.sent" ;;
        term)
            sleep "$TERM_S"
            echo "SENT term count=0 seconds=$TERM_S" > "$w.sent"
            ;;
        *) die "unknown load $load" ;;
    esac
    sleep "$SETTLE_S"
    python3 "$D0/counters.py" "$PID" "${IRQS// /,}" after > "$w.d0a"
    qrun "$QUBE" "$QQ/agent.sh irq; $QQ/apps.sh evstate $tag" > "$w.qa"
    if [ "$load" = term ]; then qrun "$QUBE" "$QQ/apps.sh term stop" > /dev/null; fi
    echo "$(cat "$w.sent") arm_seen=$(arm_of_pid "$PID") pid=$PID" > "$w.sent"
    python3 "$D0/abline.py" "$OUT/ab.jsonl" "$pair" "$arm" "$load" "$tag" "$w.d0b" "$w.d0a" "$w.qb" "$w.qa" "$w.sent"
}

run_arm() {
    local pair=$1 arm=$2 tag=p$1-$2 load t0
    log "PAIR $pair ARM $arm: fresh start of $QUBE"
    start_fresh "$QUBE" > /dev/null
    qpush "$QUBE"
    bash "$D0/launch.sh" "$QUBE" "$arm" "$OUT" "$tag"
    # shellcheck source=/dev/null
    . "$OUT/launch-$tag.env"
    qrun "$QUBE" "$QQ/apps.sh session 120"
    qrun "$QUBE" "$QQ/apps.sh evwin $tag 480x320"
    xrun python3 "$D0/xq.py" wait "$QUBE" "perf2bm-guid-$tag" present 30
    xrun python3 "$D0/xq.py" configure "$QUBE" "perf2bm-guid-$tag" 100 100 - - > /dev/null
    sleep 2
    for load in ${LOADS//,/ }; do
        window "$pair" "$arm" "$load" "$tag"
    done
    [ "$(arm_of_pid "$PID")" = "$arm" ] || die "pid $PID no longer runs the $arm arm (it runs $(arm_of_pid "$PID"))"
    log "PAIR $pair ARM $arm: qvm-shutdown with the windows open"
    t0=$SECONDS
    qvm-shutdown --wait --timeout 120 "$QUBE"
    if poll_for 60 bash -c "! kill -0 $PID 2> /dev/null"; then
        echo "SHUTDOWN tag=$tag qube halted after $((SECONDS - t0)) s, qubes-guid $PID gone"
    else
        echo "SHUTDOWN tag=$tag qubes-guid $PID still runs $((SECONDS - t0)) s after the shutdown began"
    fi
    cp "/var/log/qubes/guid.$QUBE.log" "$OUT/guid-$tag.log"
}

for pair in $(seq 1 "$PAIRS"); do
    case $ORDER in
        AB) arms="stock patched" ;;
        BA) arms="patched stock" ;;
        alt) if [ $((pair % 2)) = 1 ]; then arms="stock patched"; else arms="patched stock"; fi ;;
    esac
    for arm in $arms; do
        run_arm "$pair" "$arm"
    done
done
log "AB-END $(wc -l < "$OUT/ab.jsonl") windows in $OUT/ab.jsonl"
