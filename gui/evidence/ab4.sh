#!/bin/bash
# root, throwaway qube: end-to-end check of the patched dummyqbs driver through the real GUI agent -> dom0 path
exec >> /tmp/ab4.log 2>&1
DRV=/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so
mount --bind /tmp/dummyqbs_drv.patched.so $DRV && echo "bind-mounted patched driver: $(sha256sum < $DRV)"
mkdir -p /run/systemd/system/qubes-gui-agent.service.d
printf '[Service]\nTimeoutStartSec=900\n' > /run/systemd/system/qubes-gui-agent.service.d/zz-perf-timeout.conf
systemctl daemon-reload
date; systemctl restart qubes-gui-agent; echo "restart rc=$?"; date
sleep 20
XP=$(pgrep -x Xorg); echo "Xorg pid $XP: $(grep -c gntalloc /proc/$XP/maps) gntalloc mappings; driver mapped: $(grep -c 'tmp/dummyqbs_drv.patched.so\|dummyqbs_drv.so' /proc/$XP/maps)"
grep -m1 dummyqbs_drv /proc/$XP/maps
runuser -u user -- env DISPLAY=:0 NO_AT_BRIDGE=1 xfce4-terminal --disable-server -T pbgui-e2e --geometry 120x40 -x bash -c 'while :; do clear; ls -l /usr/bin | head -38; sleep 0.25; done' &
sleep 40
AG=$(pgrep -x qubes-gui)
python3 /tmp/abmeas.py $XP 30 patched-e2e $(pgrep -n -x xfce4-terminal)
echo "agent pid $AG alive: $(test -d /proc/$AG && echo yes)"
grep -h "can't dump\|Failed to get window dump" /home/user/.local/share/xorg/Xorg.0.log /var/log/Xorg.0.log /home/user/.xsession-errors 2>/dev/null | tail -3; echo "dump-error lines: $(grep -h -c "can't dump" /home/user/.local/share/xorg/Xorg.0.log 2>/dev/null)"
echo ab4 measured
