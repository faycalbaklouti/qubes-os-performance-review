set -u
. /tmp/perf2bm-d0/lib.sh
QUBE=perf2bm-gui-1
require_throwaway "$QUBE"
x_session
echo "-- qube Xorg :0 driver now"
qrun "$QUBE" 'XP=$(python3 /tmp/perf2bm/qube/xorgpid.py :0); /tmp/perf2bm/qube/loaded-driver.sh $XP'
echo "-- start the window-check clients (wins.py, tray.py, 100x30 terminal, glxgears)"
qrun "$QUBE" '/tmp/perf2bm/qube/clients.sh start' > /dev/null
wid=$(xrun xdotool search --name 'perf2bm-wc-term' | head -1)
echo "terminal dom0 window $wid"
echo "-- dom0 work area and the terminal's window state, before any resize"
xrun xprop -root _NET_WORKAREA
xrun xprop -id "$wid" _NET_WM_STATE
xrun xdotool getwindowgeometry "$wid"
echo "-- the kit's resize (xdotool windowsize 800 500), 5 s later"
xrun xdotool windowsize "$wid" 800 500
sleep 5
xrun xprop -id "$wid" _NET_WM_STATE
xrun xdotool getwindowgeometry "$wid"
echo "-- xdotool windowstate support in dom0"
xrun xdotool help 2>&1 | grep -c windowstate
qrun "$QUBE" '/tmp/perf2bm/qube/clients.sh stop'
echo "clients stopped"
