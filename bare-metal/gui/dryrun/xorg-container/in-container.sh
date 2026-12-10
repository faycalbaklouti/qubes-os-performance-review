#!/bin/bash
# Runs inside the Fedora 44 container started by dryrun/xorg-container/run.sh (no Xen).
# Installs the shipped qubes-gui-agent RPM files, starts the real Fedora 44 Xorg with the kit's stock and
# patched dummyqbs drivers through the kit's own private-window.sh (the lab A/B method), runs every
# workload, then the lab's window-kind check on the private Xorg, and finally analyze.py on the output.
set -euo pipefail
VER=$1
DUR=${DUR:-10}
WARMUP=${WARMUP:-8}
WORKLOADS=${WORKLOADS:-idle term gtkimg browser}
PAIRS=${PAIRS:-1}
WINCHECK=${WINCHECK:-1}
OUT=/out
step() { printf '\n### %s\n' "$*"; }

step "install Xorg, the workload clients and the shipped $VER RPM files (rpm --nodeps --noscripts)"
dnf -y -q --setopt=keepcache=True --setopt=install_weak_deps=False install \
    xorg-x11-server-Xorg xen-libs mesa-libgbm libdrm python3 python3-gobject python3-cairo python3-xlib gtk3 gobject-introspection \
    xfce4-terminal firefox dejavu-sans-fonts dejavu-sans-mono-fonts procps-ng util-linux gcc libXcomposite libXext \
    rpm cpio
rpm -i --nodeps --noscripts "/srpms/qubes-gui-agent-$VER.x86_64.rpm"
rpm -q xorg-x11-server-Xorg xfce4-terminal firefox gtk3 python3-gobject gobject-introspection qubes-gui-agent | tee "$OUT/container-packages.txt"
useradd -m user

step "LD_PRELOAD stand-in for libxengnttab (container only)"
mkdir -p /opt/fakegnt /dev/xen
gcc -O2 -Wall -Wextra -Werror -shared -fPIC -o /opt/fakegnt/fakegntalloc.so /kit/dryrun/xorg-container/fakegntalloc.c

step "xorg-qubes.conf from the $VER template, filled in the way qubes-run-xorg does"
mkdir -p /tmp/src
rpm2cpio "/srpms/qubes-gui-agent-$VER.src.rpm" | (cd /tmp/src && cpio -idm --quiet '*.tar.gz')
tar -xzf /tmp/src/*.tar.gz -C /tmp/src --wildcards '*/appvm-scripts/etc/X11/xorg-qubes.conf.template'
sed -e 's/%MEM%/16384/' -e 's/%DEPTH%/24/' -e 's/%MODELINE%/95.2 1920 1921 1922 1923 1080 1081 1082 1083/' \
    -e 's/%HSYNC_START%/49/' -e 's/%HSYNC_END%/50/' -e 's/%VREFR_START%/45/' -e 's/%VREFR_END%/46/' \
    -e 's/%RES%/QB1920x1080/' -e 's/%GUI_DOMID%/0/' /tmp/src/*/appvm-scripts/etc/X11/xorg-qubes.conf.template \
    > /etc/X11/xorg-qubes.conf
grep -n -E 'Driver|GUIDomID|Modeline' /etc/X11/xorg-qubes.conf

step "kit files into the qube layout (/tmp/perf2bm)"
mkdir -p /tmp/perf2bm/drivers
cp -a /kit/kit/qube /tmp/perf2bm/
cp "/kit/kit/drivers/$VER"/* /tmp/perf2bm/drivers/
(cd /tmp/perf2bm/drivers && sha256sum -c SHA256SUMS)

export XORG_CMD="env LD_PRELOAD=/opt/fakegnt/fakegntalloc.so /usr/libexec/Xorg"
export XORG_VT_ARGS="-sharevts -novtswitch"
export MOZ_DISABLE_CONTENT_SANDBOX=1 MOZ_DISABLE_GMP_SANDBOX=1 MOZ_DISABLE_RDD_SANDBOX=1 MOZ_DISABLE_SOCKET_PROCESS_SANDBOX=1
R=$OUT/results
mkdir -p "$R"
step "A/B windows with the kit's private-window.sh: ${DUR}s measurement, ${WARMUP}s warm-up (container timings, not the host's)"
{
    echo "RUN mode=private qube=container workloads=${WORKLOADS// /,} pairs=$PAIRS seconds=$DUR warmup=$WARMUP order=stock,patched"
    for wl in $WORKLOADS; do
        for pair in $(seq "$PAIRS"); do
        for v in stock patched; do
            tag=private-$wl-$pair-$v
            echo "WINDOW mode=private workload=$wl variant=$v tag=$tag start=$(date -u +%FT%TZ)"
            /tmp/perf2bm/qube/private-window.sh "$v" "$wl" "$DUR" "$WARMUP" || echo "WINDOW-FAILED tag=$tag"
            echo "END tag=$tag end=$(date -u +%FT%TZ)"
        done
        done
    done
    echo "AB-DONE mode=private"
} 2>&1 | tee "$R/ab-private.log"

step "window kinds (the lab's wincheck method: wins.py on the private Xorg :1 with composite redirection)"
WC_VARIANTS="stock patched"
[ "$WINCHECK" = 1 ] || WC_VARIANTS=
for v in $WC_VARIANTS; do
    mkdir -p /tmp/wc
    $XORG_CMD :1 -config /tmp/perf2bm/run/private/xorg-ab.conf -modulepath "/tmp/perf2bm/run/private/mod_$v,/usr/lib64/xorg/modules" \
        -logfile "/tmp/wc/Xorg.1.wc.$v.log" -nolisten tcp -noreset $XORG_VT_ARGS > /dev/null 2>&1 &
    XP=$!
    for _ in $(seq 60); do runuser -u user -- env DISPLAY=:1 python3 -c 'import ctypes, sys
x = ctypes.CDLL("libX11.so.6"); x.XOpenDisplay.restype = ctypes.c_void_p; sys.exit(0 if x.XOpenDisplay(None) else 1)' && break; sleep 1; done
    runuser -u user -- env DISPLAY=:1 python3 /tmp/perf2bm/qube/redirect.py &
    RP=$!
    sleep 3
    runuser -u user -- env DISPLAY=:1 python3 /tmp/perf2bm/qube/wins.py 120 > "/tmp/wc/wins-$v.log" 2>&1 &
    WP=$!
    for _ in $(seq 60); do grep -q READY "/tmp/wc/wins-$v.log" && break; sleep 1; done
    {
        echo "== $v: $(/tmp/perf2bm/qube/loaded-driver.sh "$XP" "/tmp/perf2bm/drivers/dummyqbs_drv.$v.so")"
        echo "wins.py: $(tr '\n' ';' < "/tmp/wc/wins-$v.log")"
        python3 - "$XP" << 'PY'
import sys
h = {}
for l in open("/proc/%s/maps" % sys.argv[1]):
    if l.rstrip().endswith("/dev/xen/gntalloc"):
        a, b = (int(x, 16) for x in l.split()[0].split("-")); p = (b - a) // 4096; h[p] = h.get(p, 0) + 1
print("granted (emulated) mappings: %d, by size (pages:count) %s" % (sum(h.values()), sorted(h.items())))
PY
        runuser -u user -- env DISPLAY=:1 python3 - << 'PY'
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
        echo "Xorg.1 log: $(grep -c "can.t dump\|Failed to allocate" "/tmp/wc/Xorg.1.wc.$v.log" || true) dump/allocation errors"
    } 2>&1 | tee -a "$R/wincheck-private.txt"
    kill "$WP" "$RP" 2> /dev/null || true
    kill "$XP"
    for _ in $(seq 20); do kill -0 "$XP" 2> /dev/null || break; sleep 1; done
done

step "analyze.py on the container output (one pair per workload: the verdicts will say INSUFFICIENT; this checks the format)"
python3 /kit/kit/analyze.py "$R" | tee "$R/RESULTS.md"
cp /tmp/perf2bm/run/private/Xorg.1.*.log "$OUT/" 2> /dev/null || true
step "done"
