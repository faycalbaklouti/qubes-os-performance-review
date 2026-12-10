#!/bin/bash
# usage: screensaver.sh state TAG | off | restore
# The dom0 screen saver, as the host rules ask. state: query, logind LockedHint, xset, processes and how many colours
# the screen shows. off: save what was found (first call only), turn the X screen saver and DPMS off,
# deactivate xfce4-screensaver, keep it off with --poke every 30 s (3 h cap; the org.freedesktop.ScreenSaver
# inhibit is not offered on this session bus) and prove the screen shows more than one colour.
# restore: stop the poke loop and put back what off found.
set -uo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
S=$OUTD/screensaver
mkdir -p "$S"
chown "$XUSER" "$S"
x_session

state() {
    echo "== dom0 screen saver ($1) $(date -u +%FT%TZ)"
    pgrep -a -u "$XUSER" -f 'xfce4-screensav|xss-lock|xfce4-power-man|xscreensaver|light-locker' | sed 's/^/process /' || echo "process none"
    echo "query: $(xdbus xfce4-screensaver-command --query 2>&1 | tr '\n' ' ')"
    local sid
    sid=$(loginctl show-user "$XUSER" -p Display --value 2> /dev/null || true)
    echo "logind session=${sid:-none} $(if [ -n "$sid" ]; then loginctl show-session "$sid" -p LockedHint -p IdleHint | tr '\n' ' '; fi)"
    xrun xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p' | sed 's/^/xset /'
    echo "poke loop: $(cat "$S/poke.pid" 2> /dev/null || echo none)"
    xrun python3 "$D0/xq.py" rootcolours
}

case ${1:-} in
    state)
        state "${2:-now}" | tee "$S/state-${2:-now}.txt"
        ;;
    off)
        state before-off | tee "$S/state-before-off.txt"
        if [ ! -s "$S/found.env" ]; then
            xs=$(xrun xset q)
            {
                echo "ACTIVE=$(xdbus xfce4-screensaver-command --query 2>&1 | grep -q 'is active' && echo yes || echo no)"
                echo "S_TIMEOUT=$(awk '/timeout:/ {print $2}' <<< "$xs")"
                echo "S_CYCLE=$(awk '/timeout:/ {print $4}' <<< "$xs")"
                echo "DPMS=$(grep -q 'DPMS is Enabled' <<< "$xs" && echo on || echo off)"
                awk '/Standby:/ {print "STANDBY=" $2; print "SUSPEND=" $4; print "OFF=" $6}' <<< "$xs"
                echo "MONITOR=$(awk '/Monitor is/ {print $3}' <<< "$xs")"
            } > "$S/found.env"
        fi
        sed 's/^/found /' "$S/found.env"
        xrun xset dpms force on
        xrun xset s reset
        xrun xset s off
        xrun xset -dpms
        xdbus xfce4-screensaver-command --deactivate 2>&1
        if ! { [ -s "$S/poke.pid" ] && kill -0 "$(cat "$S/poke.pid")" 2> /dev/null; }; then
            # shellcheck disable=SC2016
            xdbus setsid -f bash -c 'echo $$ > "$1"; end=$((SECONDS + 10800)); while [ $SECONDS -lt $end ]; do xfce4-screensaver-command --poke > /dev/null 2>&1; sleep 30; done' \
                poke "$S/poke.pid" > /dev/null 2>&1 < /dev/null
        fi
        sleep 3
        state after-off | tee "$S/state-after-off.txt"
        n=$(sed -n 's/^ROOTCOLOURS distinct=\([0-9]*\).*/\1/p' "$S/state-after-off.txt")
        if [ "${n:-0}" -gt 1 ]; then
            echo "SCREEN VISIBLE: $n colours on the 32-pixel grid; screen saver deactivated, poke loop pid $(cat "$S/poke.pid" 2> /dev/null)"
        else
            echo "SCREEN NOT PROVEN VISIBLE: ${n:-0} colour(s); do not judge dom0 pixels"
            exit 1
        fi
        ;;
    restore)
        p=$(cat "$S/poke.pid" 2> /dev/null || true)
        if [ -n "$p" ]; then kill "$p" 2> /dev/null || true; fi
        rm -f "$S/poke.pid"
        if [ -s "$S/found.env" ]; then
            # shellcheck source=/dev/null
            . "$S/found.env"
            xrun xset s "${S_TIMEOUT:-600}" "${S_CYCLE:-300}"
            if [ "${DPMS:-on}" = on ]; then
                xrun xset +dpms
                xrun xset dpms "${STANDBY:-600}" "${SUSPEND:-0}" "${OFF:-900}"
            else
                xrun xset -dpms
            fi
            if [ "${ACTIVE:-no}" = yes ]; then xdbus xfce4-screensaver-command --activate 2>&1; fi
            if [ "${MONITOR:-On}" = Off ]; then xrun xset dpms force off; fi
            mv "$S/found.env" "$S/found.env.restored"
            echo "RESTORED screen saver as found: $(tr '\n' ' ' < "$S/found.env.restored")"
        else
            echo "RESTORE: nothing recorded by 'off', nothing changed"
        fi
        state after-restore | tee "$S/state-after-restore.txt"
        ;;
    *) die "usage: screensaver.sh state TAG | off | restore" ;;
esac
