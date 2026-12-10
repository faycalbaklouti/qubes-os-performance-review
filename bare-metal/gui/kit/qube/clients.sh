#!/bin/bash
# usage: clients.sh start|stop
# Window kinds for the functional check, on the qube's real display :0: the lab's wins.py (normal window
# resized, unmapped and mapped again, with a client pixmap copied in; ARGB depth-32 window resized;
# override-redirect window resized; shaped window; raw XEMBED icon), the lab's tray.py (GTK3 status icon
# with a known two-colour image) and a redrawing xfce4-terminal that dom0 resizes.
set -euo pipefail
. /tmp/perf2bm/qube/common.sh
C=$R/clients
case ${1:-} in
    start)
        mkdir -p "$C"
        chown "$XUSER" "$C"
        as_user_bg :0 "$C/wins.log" python3 "$Q/wins.py" 900
        wait_for 120 "wins.py READY" grep -q READY "$C/wins.log"
        as_user_bg :0 "$C/tray.log" python3 "$Q/tray.py" 900
        # 80x24 fits a 1024x768 dom0 screen: at 100x30 xfwm4 maximized the window and the dom0 resize had no effect
        as_user_bg :0 "$C/term.log" xfce4-terminal --disable-server -T perf2bm-wc-term --geometry 80x24 \
            -x bash -c 'while :; do clear; ls -l /usr/bin | head -28; sleep 0.25; done'
        if command -v glxgears > /dev/null; then
            as_user_bg :0 "$C/glxgears.log" glxgears -geometry 200x200+900+300
        fi
        sleep 15
        echo "CLIENTS wins.py: $(tr '\n' ';' < "$C/wins.log")"
        echo "CLIENTS tray.py: $(tr '\n' ';' < "$C/tray.log") glxgears: $(command -v glxgears || echo absent)"
        ;;
    stop)
        pkill -u "$XUSER" -f "$Q/wins.py" || true
        pkill -u "$XUSER" -f "$Q/tray.py" || true
        pkill -u "$XUSER" -f -- '-T perf2bm-wc-term' || true
        pkill -u "$XUSER" -x glxgears || true
        ;;
    *) echo "usage: clients.sh start|stop" >&2; exit 2 ;;
esac
