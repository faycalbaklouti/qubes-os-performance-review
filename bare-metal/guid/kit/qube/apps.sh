#!/bin/bash
# usage: apps.sh session SECONDS | evwin TAG [SIZE] | evcmd TAG CMD... | evstate TAG | term start|stop |
#        tray start|stop | clipset FILE SECONDS | clipget OUTFILE | stopall
# Qube-side actions of the guid kit (as root; GUI clients run as the user on :0).
set -euo pipefail
# shellcheck source=common.sh
. /tmp/perf2bm-guid-q/common.sh
case ${1:-} in
    session)
        t0=$SECONDS
        wait_for "${2:-120}" "the qube's X display :0" display_up
        echo "SESSION display :0 up after $((SECONDS - t0)) s; Xorg pid $(pgrep -x Xorg | head -1)"
        ;;
    evwin)
        dir=$R/ev-$2
        rm -rf "$dir"
        mkdir -p "$dir"
        chown "$XUSER" "$dir"
        as_user_bg "$dir/log" python3 "$QQ/evwin.py" "perf2bm-guid-$2" "$dir" --size "${3:-480x320}"
        wait_for 60 "evwin $2" test -s "$dir/state.json"
        echo "EVWIN $2 pid=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$dir/state.json")"
        ;;
    evcmd)
        dir=$R/ev-$2
        shift 2
        echo "$*" > "$dir/cmd.tmp"
        chown "$XUSER" "$dir/cmd.tmp"
        mv "$dir/cmd.tmp" "$dir/cmd"
        ;;
    evstate)
        cat "$R/ev-$2/state.json"
        echo
        ;;
    evmotion)
        cat "$R/ev-$2/motion.log"
        ;;
    term)
        if [ "$2" = start ]; then
            as_user_bg "$R/term.log" xfce4-terminal --disable-server -T perf2bm-guid-term --geometry 80x24 \
                -x bash -c 'while :; do clear; ls -l /usr/bin | head -28; sleep 0.25; done'
            wait_for 60 xfce4-terminal pgrep -u "$XUSER" -x xfce4-terminal > /dev/null
            echo "TERM started pid=$(pgrep -n -u "$XUSER" -x xfce4-terminal)"
        else
            pkill -u "$XUSER" -f -- '-T perf2bm-guid-term' || true
            echo "TERM stopped"
        fi
        ;;
    tray)
        if [ "$2" = start ]; then
            as_user_bg "$R/tray.log" python3 "$QQ/tray.py" 600
            echo "TRAY started"
        else
            pkill -u "$XUSER" -f "$QQ/tray.py" || true
            echo "TRAY stopped"
        fi
        ;;
    clipset)
        cp "$2" "$R/clip-in.txt"
        chown "$XUSER" "$R/clip-in.txt"
        as_user_bg "$R/clipset.log" python3 "$QQ/clip.py" set "$R/clip-in.txt" "$3"
        wait_for 30 "clip.py set" grep -q OWNING "$R/clipset.log"
        echo "CLIPSET $(cat "$R/clipset.log") sha256=$(sha256sum < "$R/clip-in.txt" | cut -c1-64)"
        ;;
    clipget)
        rm -f "$R/clip-out.txt"
        touch "$R/clip-out.txt"
        chown "$XUSER" "$R/clip-out.txt"
        as_user python3 "$QQ/clip.py" get "$R/clip-out.txt" 15
        cp "$R/clip-out.txt" "$2"
        echo "CLIPGET bytes=$(stat -c %s "$2") sha256=$(sha256sum < "$2" | cut -c1-64)"
        ;;
    stopall)
        pkill -u "$XUSER" -f "$QQ/" || true
        pkill -u "$XUSER" -f -- '-T perf2bm-guid-term' || true
        echo "STOPPED all kit clients"
        ;;
    *)
        echo "usage: see the header of $0" >&2
        exit 2
        ;;
esac
