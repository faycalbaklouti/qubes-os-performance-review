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
