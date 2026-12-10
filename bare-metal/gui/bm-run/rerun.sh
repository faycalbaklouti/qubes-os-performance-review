#!/bin/bash
# GUI lane rerun with the dom0 screen saver off: window check for both drivers, then (before BA_DEADLINE, epoch s)
# three e2e gtkimg pairs in BA order, then restore, collect, analyze and destroy. Detached (setsid -f).
L=./bm-run
RR=./results/rerun-ss-off
BA_DEADLINE=${1:?BA deadline as epoch seconds}
cd ./kit || exit 1
LOG=$L/rerun.console.log
{
    echo "RERUN-START $(date -u +%FT%TZ) ba_deadline=$(date -u -d "@$BA_DEADLINE" +%FT%TZ)"
    if ! "$L/kit.sh" -o "$RR" create push wincheck restore collect analyze; then
        echo "RERUN-WINCHECK-FAILED $(date -u +%FT%TZ)"
    else
        echo "RERUN-WINCHECK-DONE $(date -u +%FT%TZ)"
        if [ "$(date +%s)" -lt "$BA_DEADLINE" ]; then
            if "$L/kit.sh" -o "$RR" --order BA --workloads gtkimg ab-e2e; then
                echo "RERUN-BA-DONE $(date -u +%FT%TZ)"
                "$L/kit.sh" -o "$RR" restore collect analyze
                echo "RERUN-FINAL-RC=$? $(date -u +%FT%TZ)"
            else
                echo "RERUN-BA-FAILED $(date -u +%FT%TZ) (run-ab.sh may still run in dom0: check before destroy)"
                echo "RERUN-END $(date -u +%FT%TZ)"
                exit 1
            fi
        else
            echo "RERUN-BA-SKIPPED past the deadline $(date -u +%FT%TZ)"
        fi
    fi
    "$L/kit.sh" -o "$RR" destroy
    echo "RERUN-DESTROY-RC=$? $(date -u +%FT%TZ)"
    echo "RERUN-END $(date -u +%FT%TZ)"
} >> "$LOG" 2>&1 < /dev/null
