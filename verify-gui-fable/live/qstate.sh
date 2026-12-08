#!/bin/bash
# qube side (root): state of the X server, read-only
XP=$(pgrep -x Xorg | head -1)
echo "Xorg pid $XP driver: $(grep -m1 -o "[^ ]*dummyqbs_drv[^ ]*" /proc/$XP/maps) sha256(mapped file)=$(sha256sum < /usr/lib64/xorg/modules/drivers/dummyqbs_drv.so | cut -c1-16)"
python3 - $XP <<"PY"
import sys
h = {}
for l in open("/proc/%s/maps" % sys.argv[1]):
    if l.rstrip().endswith("/dev/xen/gntalloc"):
        a, b = (int(x, 16) for x in l.split()[0].split("-")); p = (b - a) // 4096; h[p] = h.get(p, 0) + 1
print("granted mappings: %d, pages %d, by size (pages:count) %s" % (sum(h.values()), sum(k * v for k, v in h.items()), sorted(h.items())))
PY
L=/home/user/.local/share/xorg/Xorg.0.log
echo "Xorg log: cant-dump-no-grant=$(grep -c "can.t dump window without grant" $L) not-realized=$(grep -c "can.t dump not realized" $L) grant-alloc-fail=$(grep -c "Failed to allocate" $L) invalid-dim=$(grep -c "invalid dimensions" $L)"
echo "agent: pid $(pgrep -x qubes-gui) failed-dump-lines=$(journalctl -b -u qubes-gui-agent --no-pager 2>/dev/null | grep -c "Failed to get window dump")"
