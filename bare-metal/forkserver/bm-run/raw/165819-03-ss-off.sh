set -u
echo "== deactivate the dom0 screen saver for the forkserver run $(date -u +%FT%TZ)"
spid=$(pgrep -o -u user -x xfce4-session)
uid=$(id -u user)
env_of() { tr '\0' '\n' < "/proc/$spid/environ" | sed -n "s/^$1=//p"; }
DISP=$(env_of DISPLAY)
XA=$(env_of XAUTHORITY)
BUS=$(env_of DBUS_SESSION_BUS_ADDRESS)
X() {
    runuser -u user -- env DISPLAY="$DISP" XAUTHORITY="$XA" XDG_RUNTIME_DIR="/run/user/$uid" \
        DBUS_SESSION_BUS_ADDRESS="${BUS:-unix:path=/run/user/$uid/bus}" "$@"
}
S=/tmp/perf2fork-ss
sid=$(loginctl show-user user -p Display --value 2> /dev/null)
if [ "$(loginctl show-session "$sid" -p LockedHint --value)" != no ]; then echo "STOP: session is locked or LockedHint unknown"; exit 1; fi
mkdir -p "$S"
chown user "$S"
echo "-- 1. monitor on, X screen saver timer and DPMS off (restore: xset s 600 300, +dpms, dpms 600 0 900, --activate, dpms force off)"
X xset dpms force on
X xset s reset
X xset s off
X xset -dpms
echo "-- 2. xfce4-screensaver-command --deactivate"
X xfce4-screensaver-command --deactivate 2>&1
sleep 2
X xfce4-screensaver-command --query 2>&1
echo "-- 3. keep it off: --poke every 30 s (10800 s cap); --query logged every 10th poke"
X setsid -f bash -c 'echo $$ > /tmp/perf2fork-ss/poke.pid; end=$((SECONDS + 10800)); i=0; while [ $SECONDS -lt $end ]; do xfce4-screensaver-command --poke > /dev/null 2>&1; rc=$?; if [ $((i % 10)) -eq 0 ]; then echo "$(date -u +%FT%TZ) poke=$i rc=$rc $(xfce4-screensaver-command --query 2>&1 | head -n 1)"; fi; i=$((i + 1)); sleep 30; done' > "$S/poke.log" 2>&1 < /dev/null
sleep 2
p=$(cat "$S/poke.pid" 2> /dev/null)
echo "poke loop pid=$p: $(ps -o user=,args= -p "$p" 2> /dev/null)"
cat "$S/poke.log"
echo "-- state after"
X xfce4-screensaver-command --query 2>&1
X xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p'
