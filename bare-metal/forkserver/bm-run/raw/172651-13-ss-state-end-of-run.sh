set -u
echo "== dom0 screen saver state $(date -u +%FT%TZ), read-only"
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
echo "xfce4-session pid=$spid started=$(ps -o lstart= -p "$spid") DISPLAY=$DISP bus=${BUS:-unset}"
echo "-- processes (pgrep -af matches the full command line; names are cut to 15 characters)"
pgrep -af 'xfce4-screensav|xss-lock|xfce4-power-man' | while read -r p rest; do
    echo "$p ppid=$(ps -o ppid= -p "$p" | tr -d ' ') started=$(ps -o lstart= -p "$p") $rest"
done
echo "-- xfce4-screensaver-command --query"; X xfce4-screensaver-command --query 2>&1
echo "-- xfce4-screensaver-command --time"; X xfce4-screensaver-command --time 2>&1
sid=$(loginctl show-user user -p Display --value 2> /dev/null)
echo "-- logind session $sid"; loginctl show-session "$sid" -p LockedHint -p IdleHint -p IdleSinceHint -p Active -p State 2>&1
echo "-- xset q"; X xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p'
echo "-- xfwm4"; for p in use_compositing unredirect_overlays; do echo "$p=$(X xfconf-query -c xfwm4 -p /general/$p 2>&1)"; done
echo "-- poke loops or perf2fork-ss files: $(pgrep -fc 'screensaver-command --poke|perf2fork-ss' || true) / $(ls -d /tmp/perf2fork-ss 2>&1)"
echo "-- viewable override-redirect top-level windows and root colours (python3-xlib)"
X python3 - << 'PY'
from Xlib import X, display, Xatom
d = display.Display(); s = d.screen(); root = s.root
pid_atom = d.intern_atom('_NET_WM_PID')
for w in root.query_tree().children:
    try:
        a = w.get_attributes()
        if not a.override_redirect or a.map_state != X.IsViewable:
            continue
        g = w.get_geometry()
        if g.width < 200:
            continue
        cls = w.get_wm_class()
        pid = w.get_full_property(pid_atom, Xatom.CARDINAL)
        print('OR window 0x%x %dx%d+%d+%d class=%s pid=%s' % (w.id, g.width, g.height, g.x, g.y, cls, pid.value[0] if pid else '-'))
    except Exception as e:
        pass
cols = set()
for y in range(0, s.height_in_pixels, 32):
    for x in range(0, s.width_in_pixels, 32):
        b = root.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
        cols.add('%02x%02x%02x' % (b[2], b[1], b[0]))
print('root grab: %d distinct colours on a 32 px grid %s' % (len(cols), sorted(cols)[:8]))
PY
