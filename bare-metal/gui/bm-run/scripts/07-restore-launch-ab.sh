set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
cat > "$BR/ab-run.sh" << 'EOF'
#!/bin/bash
# GUI lane: both A/B modes, then restore, collect, analyze; detached from any ssh session (start with setsid -f).
# Stops after a failed A/B step instead of starting the next mode, so two runs never overlap in dom0
# (if the follow ssh drops, run-ab.sh keeps running in dom0: re-attach with kit.sh follow MODE).
# usage: ab-run.sh [kit options...]   (defaults: 4 loads x 3 ABAB pairs, 30 s warm-up, 40 s windows)
L=./bm-run
cd ./kit || exit 1
LOG=$L/ab-run.console.log
{
    echo "LANE-AB-START $(date -u +%FT%TZ) options: $*"
    "$L/kit.sh" "$@" ab-private || { echo "AB-PRIVATE-RC=$? stopped; LANE-AB-END $(date -u +%FT%TZ)"; exit 1; }
    echo "AB-PRIVATE-RC=0"
    "$L/kit.sh" "$@" ab-e2e || { echo "AB-E2E-RC=$? stopped; LANE-AB-END $(date -u +%FT%TZ)"; exit 1; }
    echo "AB-E2E-RC=0"
    "$L/kit.sh" "$@" restore collect analyze
    echo "FINISH-RC=$?"
    echo "LANE-AB-END $(date -u +%FT%TZ)"
} >> "$LOG" 2>&1 < /dev/null
EOF
chmod 755 "$BR/ab-run.sh"; bash -n "$BR/ab-run.sh" && echo "ab-run.sh syntax OK"
echo "== restore the qube's own session to the packaged driver before private mode $(date -u +%FT%TZ)"
cd "$G/kit"
"$BR/kit.sh" restore
mv "$OUT/restore.txt" "$OUT/restore-before-ab.txt"
grep -q '^RESTORED ' "$OUT/restore-before-ab.txt"
echo "== start the detached A/B run $(date -u +%FT%TZ)"
rm -f "$BR/ab-run.console.log"
setsid -f bash "$BR/ab-run.sh" > /dev/null 2>&1 < /dev/null
sleep 5
cat "$BR/ab-run.console.log"
