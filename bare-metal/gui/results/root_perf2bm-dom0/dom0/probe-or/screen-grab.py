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
