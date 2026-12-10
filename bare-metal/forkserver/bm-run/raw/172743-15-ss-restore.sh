set -u
echo "== put the dom0 screen saver back as it was found at 16:58 $(date -u +%FT%TZ)"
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
echo "-- poke loop log (every 10th poke)"; cat "$S/poke.log" 2> /dev/null
p=$(cat "$S/poke.pid" 2> /dev/null || true)
if [ -n "$p" ]; then kill "$p" 2> /dev/null; fi
sleep 1
if [ -n "$p" ] && ps -p "$p" > /dev/null; then echo "poke loop $p still running"; else echo "poke loop ${p:-?} stopped"; fi
echo "-- X screen saver timer and DPMS back to the recorded values (s 600 300, DPMS enabled 600 0 900)"
X xset s 600 300
X xset +dpms
X xset dpms 600 0 900
echo "-- xfce4-screensaver back to active, as found"
X xfce4-screensaver-command --activate 2>&1
sleep 2
echo "-- monitor back to off, as found"
X xset dpms force off
rm -rf "$S"
echo "removed $S: $([ -e "$S" ] && echo NO || echo yes)"
