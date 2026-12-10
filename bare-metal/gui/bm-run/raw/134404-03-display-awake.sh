set -u
pid=$(pgrep -o -u user -x xfce4-session)
DISP=$(tr '\0' '\n' < /proc/$pid/environ | sed -n 's/^DISPLAY=//p')
XA=$(tr '\0' '\n' < /proc/$pid/environ | sed -n 's/^XAUTHORITY=//p')
X() { runuser -u user -- env DISPLAY="$DISP" XAUTHORITY="$XA" "$@"; }
echo "-- before"; X xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p'
echo "-- pointer"; X xdotool getmouselocation
X xset dpms force on
X xset s reset
X xset s off
X xset -dpms
sleep 2
echo "-- after (restore later to: s 600 300, noblank, noexpose, +dpms, dpms 600 0 900)"; X xset q | sed -n '/^Screen Saver/,/timeout/p;/^DPMS/,$p'
