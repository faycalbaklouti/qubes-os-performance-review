#!/bin/bash
# usage: workload.sh start|stop|pid|frames WORKLOAD [DISPLAY]    workload.sh stopall
# WORKLOAD: term    the lab A/B load (impl/gui/live/ab.sh): xfce4-terminal 120x40, full redraw 4x/s
#           gtkimg  GTK3 window repainted completely at a fixed frame rate with image content
#           browser Firefox (kiosk, local page) animating an image-filled canvas at 30 fps
#           idle    no client (noise floor)
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
ACT=$1
WL=${2:-}
DPY=${3:-:0}
TERM_GEOMETRY=${TERM_GEOMETRY:-120x40}
TERM_LOOP=${TERM_LOOP:-'while :; do clear; ls -l /usr/bin | head -38; sleep 0.25; done'}
GTKIMG_SIZE=${GTKIMG_SIZE:-960x600}
GTKIMG_FPS=${GTKIMG_FPS:-30}
W=$R/$WL
PIDFILE=$W/pid

newest_pid() {
    pgrep -n -u "$XUSER" "$@"
}

start() {
    rm -rf "$W"
    mkdir -p "$W"
    chown "$XUSER" "$W"
    case $WL in
        idle)
            echo - > "$PIDFILE"
            ;;
        term)
            as_user_bg "$DPY" "$W/log" xfce4-terminal --disable-server -T perf2bm-term --geometry "$TERM_GEOMETRY" \
                -x bash -c "$TERM_LOOP"
            wait_for 60 xfce4-terminal newest_pid -x xfce4-terminal > /dev/null
            newest_pid -x xfce4-terminal > "$PIDFILE"
            ;;
        gtkimg)
            as_user_bg "$DPY" "$W/log" python3 "$Q/gtkimg.py" --title perf2bm-gtkimg --size "$GTKIMG_SIZE" \
                --fps "$GTKIMG_FPS" --frames-file "$W/frames"
            wait_for 60 "gtkimg frames" test -s "$W/frames"
            newest_pid -f "$Q/gtkimg.py" > "$PIDFILE"
            ;;
        browser)
            mkdir -p "$W/profile"
            cp "$Q/browser/user.js" "$W/profile/"
            chown -R "$XUSER" "$W"
            as_user_bg "$DPY" "$W/log" env MOZ_ENABLE_WAYLAND=0 firefox --no-remote --new-instance \
                --profile "$W/profile" --kiosk "file://$Q/browser/anim.html"
            wait_for 120 "the perf2bm-browser window" frames_browser > /dev/null
            pgrep -o -u "$XUSER" -x firefox > "$PIDFILE"
            ;;
        *)
            echo "unknown workload $WL" >&2
            exit 2
            ;;
    esac
    echo "WORKLOAD started=$WL display=$DPY pid=$(cat "$PIDFILE")"
}

frames_browser() {
    as_user "$DPY" python3 "$Q/wintitle.py" "$DPY" perf2bm-browser | sed -n 's/.*f=\([0-9][0-9]*\).*/\1/p' | grep .
}

frames() {
    case $WL in
        gtkimg) cat "$W/frames" ;;
        browser) frames_browser ;;
        *) echo na ;;
    esac
}

stop_one() {
    local pid
    pid=$(cat "$R/$1/pid" 2> /dev/null || echo -)
    if [ "$pid" != - ] && kill "$pid" 2> /dev/null; then
        wait_for 15 "workload $1 (pid $pid) to exit" bash -c "! kill -0 $pid 2> /dev/null" || kill -9 "$pid" 2> /dev/null || true
    fi
    if [ "$1" = browser ]; then pkill -KILL -u "$XUSER" -f /usr/lib64/firefox/ 2> /dev/null || true; fi
    rm -f "$R/$1/pid"
}

case $ACT in
    start) start ;;
    stop) stop_one "$WL" ;;
    stopall) for w in term gtkimg browser idle; do stop_one "$w"; done ;;
    pid) cat "$PIDFILE" ;;
    frames) frames ;;
    *) echo "usage: workload.sh start|stop|pid|frames WORKLOAD [DISPLAY] | stopall" >&2; exit 2 ;;
esac
