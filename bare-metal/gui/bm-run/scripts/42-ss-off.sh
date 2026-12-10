set -u
echo "== deactivate the dom0 screen saver for the rerun $(date -u +%FT%TZ)"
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
mkdir -p "$S"
chown user "$S"
echo "-- 1. X screen saver timer and DPMS off, monitor on (put back afterwards: s 600 300, +dpms, dpms 600 0 900)"
X xset dpms force on
X xset s reset
X xset s off
X xset -dpms
echo "-- 2. xfce4-screensaver-command --deactivate"
X xfce4-screensaver-command --deactivate 2>&1
sleep 2
X xfce4-screensaver-command --query 2>&1
echo "-- 3. hold an org.freedesktop.ScreenSaver inhibit for the run (session-bus client, 2400 s cap)"
cat > "$S/inhibit.py" << 'EOF'
import sys
import time
from gi.repository import Gio, GLib
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
for path in ('/org/freedesktop/ScreenSaver', '/ScreenSaver'):
    try:
        cookie = bus.call_sync('org.freedesktop.ScreenSaver', path, 'org.freedesktop.ScreenSaver', 'Inhibit',
                               GLib.Variant('(ss)', ('perf2bm-gui', 'GUI lane rerun with the screen on')),
                               GLib.VariantType('(u)'), Gio.DBusCallFlags.NONE, -1, None).unpack()[0]
        print('INHIBIT ok path=%s cookie=%d' % (path, cookie), flush=True)
        break
    except Exception as e:
        print('INHIBIT failed path=%s: %s' % (path, e), flush=True)
else:
    sys.exit(1)
time.sleep(float(sys.argv[1]))
EOF
chmod 644 "$S/inhibit.py"
X setsid -f python3 "$S/inhibit.py" 2400 > "$S/inhibit.log" 2>&1 < /dev/null
sleep 3
cat "$S/inhibit.log"
pgrep -af "$S/inhibit.py" || echo "INHIBITOR not running"
echo "-- state after"
X xfce4-screensaver-command --query 2>&1
X xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p'
