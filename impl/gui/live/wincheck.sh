#!/bin/bash
# qube side (root): every window kind of verify-gui-fable's wins.py on a private Xorg :1 with composite
# redirection (as the GUI agent sets up), per driver variant: which pixmaps are grant-backed, and what the
# windows contain (GetImage of a redirected window reads its backing pixmap, the memory the agent would
# send to the GUI domain).  No GUI agent and no dom0 involved.
D=/tmp/pbg
for v in "$@"; do
    /usr/libexec/Xorg :1 -config $D/xorg-ab.conf -modulepath $D/mod_$v,/usr/lib64/xorg/modules \
        -logfile $D/Xorg.1.wc.$v.log -nolisten tcp -noreset -sharevts -novtswitch vt07 &
    XP=$!
    sleep 20
    runuser -u user -- env DISPLAY=:1 python3 $D/redirect.py &
    RP=$!
    sleep 3
    runuser -u user -- env DISPLAY=:1 python3 $D/wins.py 120 > $D/wins-wc-$v.log 2>&1 &
    WP=$!
    for i in $(seq 60); do grep -q READY $D/wins-wc-$v.log && break; sleep 1; done
    echo "== $v: driver sha256 $(sha256sum < $D/mod_$v/drivers/dummyqbs_drv.so | cut -c1-16); wins.py: $(tr '\n' ';' < $D/wins-wc-$v.log)"
    python3 - $XP <<"PY"
import sys
h = {}
for l in open("/proc/%s/maps" % sys.argv[1]):
    if l.rstrip().endswith("/dev/xen/gntalloc"):
        a, b = (int(x, 16) for x in l.split()[0].split("-")); p = (b - a) // 4096; h[p] = h.get(p, 0) + 1
print("granted mappings: %d, by size (pages:count) %s" % (sum(h.values()), sorted(h.items())))
PY
    runuser -u user -- env DISPLAY=:1 python3 - <<"PY"
from Xlib import display, X
d = display.Display(); root = d.screen().root
def px(w, x, y):
    b = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
    return "%02x%02x%02x" % (b[2], b[1], b[0])
for w in root.query_tree().children:
    n = w.get_wm_name()
    if not n or not n.startswith("pbv-"):
        continue
    g = w.get_geometry(); a = w.get_attributes()
    pts = [(8, 8), (g.width // 2, g.height // 2), (g.width - 8, g.height - 8), (110, 110)]
    print("%-13s %4dx%-4d depth %2d map=%d or=%d " % (n, g.width, g.height, g.depth, a.map_state, a.override_redirect) +
          " ".join("(%d,%d)=%s" % (x, y, px(w, x, y)) for x, y in pts if 0 <= x < g.width and 0 <= y < g.height))
PY
    echo "Xorg.1 log: $(grep -c "can.t dump\|Failed to allocate" $D/Xorg.1.wc.$v.log) dump/allocation errors"
    kill $WP $RP; sleep 2; kill $XP; sleep 5; kill -9 $XP 2> /dev/null
done
