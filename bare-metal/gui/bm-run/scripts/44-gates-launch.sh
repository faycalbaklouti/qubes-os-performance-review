set -u
G=<lab-run>/gui
BR=$G/bm-run
"$BR/bin/d0run" 42-ss-off < "$BR/scripts/42-ss-off.sh"
out=$("$BR/bin/d0run" 43-gates2 < "$BR/scripts/43-gates2.sh")
echo "$out"
if grep -q '^GATE PASS' <<< "$out"; then
    rm -f "$BR/rerun.console.log"
    deadline=$(date -u -d '2026-12-10 16:54:00' +%s)
    setsid -f bash "$BR/rerun.sh" "$deadline" > /dev/null 2>&1 < /dev/null
    sleep 3
    cat "$BR/rerun.console.log"
    echo "RERUN LAUNCHED $(date -u +%FT%TZ)"
else
    echo "GATES FAILED: rerun not launched; restore the screen saver and report"
fi
