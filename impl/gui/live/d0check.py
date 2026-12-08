#!/usr/bin/python3
# dom0 side: what does dom0 actually display for every window of the qube?  (python-xlib GetImage, read-only)
import sys
from Xlib import display, X
vm = sys.argv[1]; d = display.Display(); root = d.screen().root
A = d.intern_atom("_QUBES_VMNAME"); out = []
def px(w, x, y):
    try:
        im = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff); b = im.data
        return "%02x%02x%02x" % (b[2], b[1], b[0])
    except Exception as e: return "ERR:" + type(e).__name__
def hist(w, g):
    if g.width > 64 or g.height > 64 or g.width < 12: return ""
    try:
        b = w.get_image(0, 0, g.width, g.height, X.ZPixmap, 0xffffffff).data; h = {}
        for i in range(0, len(b), 4):
            c = "%02x%02x%02x" % (b[i + 2], b[i + 1], b[i]); h[c] = h.get(c, 0) + 1
        return " colours:" + ",".join("%s x%d" % kv for kv in sorted(h.items(), key=lambda kv: -kv[1])[:4])
    except Exception as e: return " hist ERR:" + type(e).__name__
def walk(w, depth=0):
    try:
        p = w.get_full_property(A, X.AnyPropertyType)
        if p is not None and bytes(p.value).decode(errors="replace") == vm:
            g = w.get_geometry(); a = w.get_attributes(); n = w.get_wm_name()
            pts = [(8, 8), (g.width // 2, g.height // 2), (g.width - 8, g.height - 8), (110, 110)]
            out.append("0x%07x %-14s %4dx%-4d map=%d or=%d " % (w.id, n, g.width, g.height, a.map_state, a.override_redirect) +
                       " ".join("(%d,%d)=%s" % (x, y, px(w, x, y)) for x, y in pts if 0 <= x < g.width and 0 <= y < g.height) + hist(w, g))
        for c in w.query_tree().children: walk(c, depth + 1)
    except Exception as e: pass
walk(root)
print("\n".join(sorted(out, key=lambda s: s.split()[1])) or "no windows for " + vm)
