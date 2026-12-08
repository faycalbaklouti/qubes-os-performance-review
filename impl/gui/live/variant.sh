#!/bin/bash
# qube side (root): switch the dummyqbs driver (bind mount), restart the GUI agent and so Xorg,
# run the terminal redraw load and measure Xorg for 40 s.
# Adapted from verify-gui-fable/live/runvariant.sh.
v=$1; D=/tmp/pbg; DRV=/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so
pkill -u user -f wins.py; pkill -x glxgears; pkill -u user -f tray.py; pkill -x xfce4-terminal; sleep 1
while mountpoint -q $DRV; do umount $DRV; done
[ "$v" = installed ] || mount --bind $D/dummyqbs_drv.$v.so $DRV
mkdir -p /run/systemd/system/qubes-gui-agent.service.d
printf "[Service]\nTimeoutStartSec=600\n" > /run/systemd/system/qubes-gui-agent.service.d/zz-pbg.conf
systemctl daemon-reload
systemctl restart qubes-gui-agent
echo "restart rc=$? variant=$v driver sha256=$(sha256sum < $DRV | cut -c1-16)"
for i in $(seq 90); do runuser -u user -- env DISPLAY=:0 xset q >/dev/null 2>&1 && break; sleep 1; done
sleep 5
U="runuser -u user -- env DISPLAY=:0 NO_AT_BRIDGE=1"
$U xfce4-terminal --disable-server -T pbg-term --geometry 100x30 -x bash -c \
    "while :; do clear; ls -l /usr/bin | head -28; sleep 0.25; done" >/dev/null 2>&1 &
sleep 15
python3 $D/measure.py 40
