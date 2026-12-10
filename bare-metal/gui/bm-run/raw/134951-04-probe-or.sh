set -u
. /tmp/perf2bm-d0/lib.sh
QUBE=perf2bm-gui-1
require_throwaway "$QUBE"
x_session
P=/tmp/perf2bm-d0/out/probe-or
mkdir -p "$P"; chown user "$P"
cat > "$P/or-timeline.py" << 'EOF'
# dom0, desktop user: timeline of every viewable override-redirect window of QUBE (pixels via GetImage), printed on change
import sys, time
from Xlib import X, display
qube, dur, step = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
d = display.Display(); root = d.screen().root; A = d.intern_atom('_QUBES_VMNAME')
def px(w, x, y):
    try:
        b = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
        return '%02x%02x%02x' % (b[2], b[1], b[0])
    except Exception as e:
        return 'ERR:' + type(e).__name__
def ors():
    out = []
    def walk(w):
        try:
            p = w.get_full_property(A, X.AnyPropertyType)
            if p is not None and bytes(p.value).decode(errors='replace') == qube:
                a = w.get_attributes(); g = w.get_geometry()
                if a.override_redirect and a.map_state == X.IsViewable and g.width > 20:
                    out.append('0x%x %dx%d+%d+%d (8,8)=%s (mid)=%s' % (w.id, g.width, g.height, g.x, g.y, px(w, 8, 8), px(w, g.width // 2, g.height // 2)))
            for c in w.query_tree().children: walk(c)
        except Exception: pass
    walk(root); return out
t0 = time.time(); last = None
while time.time() - t0 < dur:
    line = ' | '.join(ors()) or 'no viewable OR window'
    if line != last:
        print('%6.2f %s' % (time.time() - t0, line), flush=True); last = line
    time.sleep(step)
EOF
cat > "$P/screen-grab.py" << 'EOF'
# dom0, desktop user: distinct colours on a 32 px grid of the root window and of the composite overlay window
from Xlib import X, display
from Xlib.ext import composite
d = display.Display(); root = d.screen().root; g = root.get_geometry()
def grid(w, name):
    cols = set()
    for y in range(0, g.height, 32):
        for x in range(0, g.width, 32):
            b = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data; cols.add(bytes(b[:3]))
    print('%s: %d distinct colours on a %dx%d grid' % (name, len(cols), g.width // 32, g.height // 32), flush=True)
grid(root, 'root window')
ow = root.composite_get_overlay_window().overlay_window
grid(d.create_resource_object('window', ow), 'composite overlay window 0x%x' % ow)
root.composite_release_overlay_window()
EOF
qvm-run -p -u root "$QUBE" 'cat > /tmp/perf2bm/probe-or-q.py' << 'EOF'
# qube, desktop user: pixel (8,8) of window WID as the qube's X server has it, or XClearArea(exposures) on it
import ctypes as C, sys
X = C.CDLL('libX11.so.6'); UL = C.c_ulong
X.XOpenDisplay.restype = C.c_void_p; X.XOpenDisplay.argtypes = [C.c_char_p]
X.XGetImage.restype = C.c_void_p; X.XGetImage.argtypes = [C.c_void_p, UL, C.c_int, C.c_int, C.c_uint, C.c_uint, UL, C.c_int]
X.XClearArea.argtypes = [C.c_void_p, UL, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_int]
X.XSync.argtypes = [C.c_void_p, C.c_int]
class XImage(C.Structure):
    _fields_ = [('width', C.c_int), ('height', C.c_int), ('xoffset', C.c_int), ('format', C.c_int), ('data', C.POINTER(C.c_ubyte))]
d = X.XOpenDisplay(None); wid = int(sys.argv[1], 16)
if sys.argv[2] == 'pixel':
    im = X.XGetImage(d, wid, 8, 8, 1, 1, 0xffffffff, 2)
    if not im: print('QUBE pixel 0x%x: XGetImage failed' % wid)
    else:
        b = C.cast(im, C.POINTER(XImage)).contents.data
        print('QUBE pixel (8,8) of 0x%x in the qube = %02x%02x%02x' % (wid, b[2], b[1], b[0]))
else:
    X.XClearArea(d, wid, 0, 0, 0, 0, 1); X.XSync(d, 0); print('QUBE XClearArea(exposures=True) on 0x%x' % wid)
EOF
echo "-- qube Xorg :0 driver now"
qrun "$QUBE" 'XP=$(python3 /tmp/perf2bm/qube/xorgpid.py :0); /tmp/perf2bm/qube/loaded-driver.sh $XP'
echo "-- full-screen grab check (display awake since 13:44)"
xrun python3 "$P/screen-grab.py"
echo "-- start the timeline sampler (45 s), then wins.py in the qube"
xrun python3 "$P/or-timeline.py" "$QUBE" 45 0.25 > "$P/timeline.txt" 2>&1 &
S=$!
sleep 1
T0=$(date +%s.%N)
qrun "$QUBE" 'setsid runuser -u user -- env DISPLAY=:0 python3 /tmp/perf2bm/qube/wins.py 120 > /tmp/perf2bm/run/probe-wins.log 2>&1 < /dev/null & echo wins.py started'
for i in $(seq 40); do qrun "$QUBE" 'grep -q READY /tmp/perf2bm/run/probe-wins.log' && break; sleep 1; done
echo "-- wins.py log (READY after $(echo "$(date +%s.%N) - $T0" | bc) s)"; qrun "$QUBE" 'cat /tmp/perf2bm/run/probe-wins.log'
OR=$(qrun "$QUBE" "sed -n 's/^override-redirect mapped //p' /tmp/perf2bm/run/probe-wins.log")
echo "-- qube-side pixel of the OR window $OR"
qrun "$QUBE" "runuser -u user -- env DISPLAY=:0 python3 /tmp/perf2bm/probe-or-q.py $OR pixel"
sleep 3
echo "-- force a repaint of the OR window in the qube at +$(echo "$(date +%s.%N) - $T0 + 1" | bc) s on the sampler clock"
qrun "$QUBE" "runuser -u user -- env DISPLAY=:0 python3 /tmp/perf2bm/probe-or-q.py $OR clear"
wait "$S"
echo "-- dom0 timeline (sampler clock starts 1 s before wins.py; printed on change)"; cat "$P/timeline.txt"
qrun "$QUBE" 'pkill -u user -f /tmp/perf2bm/qube/wins.py; echo wins.py stopped'
