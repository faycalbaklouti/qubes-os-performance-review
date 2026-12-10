set -u
echo "== readability gates with the screen saver off $(date -u +%FT%TZ)"
spid=$(pgrep -o -u user -x xfce4-session)
uid=$(id -u user)
env_of() { tr '\0' '\n' < "/proc/$spid/environ" | sed -n "s/^$1=//p"; }
DISP=$(env_of DISPLAY)
XA=$(env_of XAUTHORITY)
X() { runuser -u user -- env DISPLAY="$DISP" XAUTHORITY="$XA" "$@"; }
mkdir -p /tmp/perf2bm-d0/out/gates
chown user /tmp/perf2bm-d0/out/gates
X python3 - << 'PY'
import time
from Xlib import X, display
d = display.Display(); s = d.screen(); root = s.root


def px(w, x, y):
    try:
        b = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
        return '%02x%02x%02x' % (b[2], b[1], b[0])
    except Exception as e:
        return 'ERR:' + type(e).__name__


cols = set()
for y in range(0, s.height_in_pixels, 32):
    for x in range(0, s.width_in_pixels, 32):
        cols.add(px(root, x, y))
print('GATE root grab: %d distinct colours on a 32 px grid %s' % (len(cols), sorted(cols)[:8]), flush=True)
wins = []
for name, orr, colour, x in (('normal', 0, 0x11aa33, 300), ('override-redirect', 1, 0xcc8800, 600)):
    w = root.create_window(x, 300, 200, 100, 0, s.root_depth, X.InputOutput, X.CopyFromParent,
                           background_pixel=colour, override_redirect=orr)
    w.set_wm_name('perf2bm-dom0-' + name)
    w.map()
    wins.append((name, w, colour))
d.sync(); time.sleep(2)
for name, w, colour in wins:
    gc = w.create_gc(foreground=colour)
    w.fill_rectangle(gc, 0, 0, 200, 100)
d.sync(); time.sleep(1.5)
ok = len(cols) > 1
for name, w, colour in wins:
    tr = w.translate_coords(root, 0, 0)
    got = px(w, 8, 8)
    print('GATE dom0 %-17s want %06x: window(8,8)=%s root at its position=%s' % (
        name, colour, got, px(root, -tr.x + 8, -tr.y + 8)), flush=True)
    if name == 'override-redirect':
        ok = ok and got == '%06x' % colour
for name, w, colour in wins:
    w.destroy()
d.sync()
print('GATE %s' % ('PASS' if ok else 'FAIL'), flush=True)
PY
X python3 /tmp/perf2bm-d0/d0shot.py perf2bm-none /tmp/perf2bm-d0/out/gates
X xdotool search --name perf2bm-dom0 || echo "no perf2bm-dom0 test windows left"
