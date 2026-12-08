#!/bin/bash
# qube side (root): start the window-type test clients (verify-gui-fable/live/wins.py and tray.py)
# and glxgears next to the running terminal, then print the X server state.
v=$1; D=/tmp/pbg
U="runuser -u user -- env DISPLAY=:0 NO_AT_BRIDGE=1"
$U python3 $D/wins.py 900 > $D/wins-$v.log 2>&1 &
sleep 30
$U glxgears -geometry 200x200+900+300 > /dev/null 2>&1 &
$U python3 $D/tray.py 900 > $D/tray-$v.log 2>&1 &
sleep 15
tr "\n" ";" < $D/wins-$v.log; echo
bash $D/qstate.sh
