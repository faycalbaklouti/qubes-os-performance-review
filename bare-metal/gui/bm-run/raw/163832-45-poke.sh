set -u
echo "== keep the dom0 screen saver inactive: --poke every 30 s, 1800 s cap $(date -u +%FT%TZ)"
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
S=/tmp/perf2bm-ss
X xfce4-screensaver-command --query 2>&1
X setsid -f bash -c 'echo $$ > /tmp/perf2bm-ss/poke.pid; end=$((SECONDS + 1800)); while [ $SECONDS -lt $end ]; do xfce4-screensaver-command --poke > /dev/null 2>&1; sleep 30; done' > "$S/poke.log" 2>&1 < /dev/null
sleep 2
echo "poke loop pid=$(cat "$S/poke.pid" 2> /dev/null) $(ps -o pid=,args= -p "$(cat "$S/poke.pid" 2> /dev/null)" 2> /dev/null)"
X xfce4-screensaver-command --query 2>&1
