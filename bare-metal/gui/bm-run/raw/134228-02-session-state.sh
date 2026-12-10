set -u
pid=$(pgrep -o -u user -x xfce4-session)
DISP=$(tr '\0' '\n' < /proc/$pid/environ | sed -n 's/^DISPLAY=//p')
XA=$(tr '\0' '\n' < /proc/$pid/environ | sed -n 's/^XAUTHORITY=//p')
X() { runuser -u user -- env DISPLAY="$DISP" XAUTHORITY="$XA" "$@"; }
echo "display=$DISP xauth=$XA"
echo "-- locker / screensaver / power processes"
pgrep -a -u user 'xscreensaver|xfce4-screensaver|light-locker|xfce4-power-manager|xss-lock|xfwm4|xfce4-panel' || true
echo "-- xset q"; X xset q 2>&1 | sed -n '/Screen Saver/,$p'
echo "-- xscreensaver state"; X xscreensaver-command -time 2>&1 | head -3 || true
echo "-- xfce4-screensaver state"; X xfce4-screensaver-command -q 2>&1 | head -3 || true
echo "-- compositor and screen via python3-xlib"
X python3 -c '
from Xlib import display
d = display.Display()
for s in ("_NET_WM_CM_S0", "_NET_WM_CM_S1"):
    o = d.get_selection_owner(d.intern_atom(s))
    print(s, "owner", hex(o) if isinstance(o, int) else o)
r = d.screen().root
print("root", r.get_geometry().width, "x", r.get_geometry().height)
'
echo "-- xfwm4 xfconf"; X xfconf-query -c xfwm4 -l 2>&1 | grep -i -E 'composit|vblank' ; X xfconf-query -c xfwm4 -p /general/use_compositing 2>&1
ls -la /etc/xdg/xfce4/xfconf/xfce-perchannel-xml/ 2>&1 | head -20
grep -H -i composit /etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml /usr/share/xfwm4/defaults 2>/dev/null | head
echo "-- power manager settings"; X xfconf-query -c xfce4-power-manager -l -v 2>&1 | head -30
echo "-- xscreensaver config"; ls -la /home/user/.xscreensaver /etc/X11/app-defaults/XScreenSaver* 2>&1 | head; grep -E '^(timeout|lock|lockTimeout|mode|dpms)' /home/user/.xscreensaver 2>/dev/null
