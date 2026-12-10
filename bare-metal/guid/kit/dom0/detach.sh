#!/bin/bash
# usage: detach.sh start NAME CMD... | follow NAME
# start: runs CMD in dom0 detached from the ssh session (setsid), output in out/NAME.log, exit status in out/NAME.rc.
# follow: prints that log until CMD ends (run it again after an ssh drop) and exits with CMD's status.
set -euo pipefail
O=/tmp/perf2bm-guid/out
mkdir -p "$O"
case ${1:-} in
    start)
        name=$2
        shift 2
        rm -f "$O/$name.rc" "$O/$name.pid"
        # shellcheck disable=SC2016
        setsid -f bash -c 'echo $$ > "$0.pid"; "$@" > "$0.log" 2>&1; echo $? > "$0.rc"' "$O/$name" "$@" < /dev/null > /dev/null 2>&1
        for _ in $(seq 50); do
            [ -s "$O/$name.pid" ] && break
            sleep 0.2
        done
        echo "STARTED $name pid=$(cat "$O/$name.pid" 2> /dev/null || echo unknown): $*"
        ;;
    follow)
        name=$2
        for _ in $(seq 100); do
            [ -s "$O/$name.pid" ] && break
            sleep 0.2
        done
        [ -s "$O/$name.pid" ] || { echo "no job $name"; exit 2; }
        tail -n +1 --pid="$(cat "$O/$name.pid")" -F "$O/$name.log" 2> /dev/null || true
        rc=$(cat "$O/$name.rc" 2> /dev/null || echo unknown)
        echo "ENDED $name rc=$rc"
        [ "$rc" = 0 ]
        ;;
    *)
        echo "usage: detach.sh start NAME CMD... | follow NAME" >&2
        exit 2
        ;;
esac
