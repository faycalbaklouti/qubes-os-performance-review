T0=$1
sleep $(( T0 + 20 - $(date +%s) ))
WID=$(runuser -u user -- env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority xdotool search --name pbgui-probe | head -1)
echo "dom0 wid=$WID"
runuser -u user -- env DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority python3 /tmp/pbgui-probe.py $T0 $WID
