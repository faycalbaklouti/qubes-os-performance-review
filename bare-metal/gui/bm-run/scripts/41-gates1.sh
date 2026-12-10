set -u
G=<lab-run>/gui
BR=$G/bm-run
RR=$G/results/rerun-ss-off
echo "== host check (HOST.md) $(date -u +%FT%TZ)"
"$BR/bin/d0run" 01-host-check-rerun < "$BR/scripts/01-host-check.sh"
echo "== kit preflight into $RR"
cd "$G/kit"
"$BR/kit.sh" -o "$RR" preflight
echo "== screen saver state before any change"
"$BR/bin/d0run" 40-ss-state-before < "$BR/scripts/40-ss-state.sh"
