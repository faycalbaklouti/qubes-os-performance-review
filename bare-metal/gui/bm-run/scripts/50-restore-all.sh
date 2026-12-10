set -u
G=<lab-run>/gui
BR=$G/bm-run
for i in $(seq 120); do grep -q '^RERUN-END' "$BR/rerun.console.log" && break; sleep 2; done
grep -E '^RERUN-' "$BR/rerun.console.log"
echo "== restore the screen saver"
"$BR/bin/d0run" 46-ss-restore < "$BR/scripts/46-ss-restore.sh"
echo "== screen saver state after the restore"
"$BR/bin/d0run" 40-ss-state-after < "$BR/scripts/40-ss-state.sh"
echo "== stock receipt"
"$BR/bin/d0run" 47-restore-proof-rerun < "$BR/scripts/47-restore-proof.sh"
