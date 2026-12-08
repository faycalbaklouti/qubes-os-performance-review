#!/bin/bash
# qube side (root): switch the dummyqbs driver by bind mount, restart the GUI agent (and so Xorg), start the test clients
v=$1; DRV=/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so
pkill -u user -f wins.py; pkill -x glxgears; pkill -u user -f tray.py; pkill -x xfce4-terminal; sleep 1
while mountpoint -q $DRV; do umount $DRV; done
[ "$v" = installed ] || mount --bind /tmp/pbv/dummyqbs_drv.$v.so $DRV
mkdir -p /run/systemd/system/qubes-gui-agent.service.d
printf "[Service]\nTimeoutStartSec=600\n" > /run/systemd/system/qubes-gui-agent.service.d/zz-pbv.conf
systemctl daemon-reload; systemctl restart qubes-gui-agent; echo "restart rc=$? variant=$v driver sha256=$(sha256sum < $DRV | cut -c1-16)"
for i in $(seq 60); do runuser -u user -- env DISPLAY=:0 xset q >/dev/null 2>&1 && break; sleep 1; done
sleep 8
U="runuser -u user -- env DISPLAY=:0 NO_AT_BRIDGE=1"
$U python3 /tmp/pbv/wins.py 600 > /tmp/pbv/wins-$v.log 2>&1 &
sleep 30
$U xfce4-terminal --disable-server -T pbv-term --geometry 100x30 -x bash -c "while :; do clear; ls -l /usr/bin | head -28; sleep 0.25; done" > /dev/null 2>&1 &
$U glxgears -geometry 200x200+900+300 > /dev/null 2>&1 &
sleep 12
$U python3 /tmp/pbv/tray.py 600 > /tmp/pbv/tray-$v.log 2>&1 &
sleep 8
cat /tmp/pbv/wins-$v.log | tr "\n" ";"; echo; bash /tmp/pbv/qstate.sh
