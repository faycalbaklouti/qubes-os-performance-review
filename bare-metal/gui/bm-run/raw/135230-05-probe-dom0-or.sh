set -u
. /tmp/perf2bm-d0/lib.sh
x_session
P=/tmp/perf2bm-d0/out/probe-or
cat > "$P/dom0-or-test.py" << 'EOF'
# dom0, desktop user: own normal + override-redirect windows (no qube involved), read back through GetImage on
# the window, on the root window and on the composite overlay window; also who owns _NET_WM_CM_S0
import time
from Xlib import X, display, Xatom
from Xlib.ext import composite
d = display.Display(); s = d.screen(); root = s.root
def px(w, x, y):
    try:
        b = w.get_image(x, y, 1, 1, X.ZPixmap, 0xffffffff).data
        return '%02x%02x%02x' % (b[2], b[1], b[0])
    except Exception as e:
        return 'ERR:' + type(e).__name__
owner = d.get_selection_owner(d.intern_atom('_NET_WM_CM_S0'))
try:
    pid = owner.get_full_property(d.intern_atom('_NET_WM_PID'), Xatom.CARDINAL)
    name = owner.get_wm_name()
    print('CM owner 0x%x name=%r pid=%s' % (owner.id, name, pid.value[0] if pid else None))
except Exception as e:
    print('CM owner 0x%x (%s)' % (owner.id, type(e).__name__))
wins = {}
for name, orr, colour, x in (('normal', 0, 0x11aa33, 300), ('override-redirect', 1, 0xcc8800, 600)):
    w = root.create_window(x, 300, 200, 100, 0, s.root_depth, X.InputOutput, X.CopyFromParent,
                           background_pixel=colour, override_redirect=orr)
    w.set_wm_name('perf2bm-dom0-' + name); w.map(); wins[name] = (w, x, colour)
d.sync(); time.sleep(2)
for name, (w, x, colour) in wins.items():
    gc = w.create_gc(foreground=colour); w.fill_rectangle(gc, 0, 0, 200, 100)
d.sync(); time.sleep(1.5)
ow = root.composite_get_overlay_window().overlay_window
for name, (w, x, colour) in wins.items():
    g = w.get_geometry(); tr = w.translate_coords(root, 0, 0)
    ax, ay = -tr.x if tr.x <= 0 else tr.x, -tr.y if tr.y <= 0 else tr.y
    print('dom0 %-17s want %06x: window(8,8)=%s  root at its position=%s  overlay at its position=%s  geometry %dx%d parent=0x%x' % (
        name, colour, px(w, 8, 8), px(root, ax + 8, ay + 8), px(ow, ax + 8, ay + 8), g.width, g.height, w.query_tree().parent.id))
cols = set(); cols_o = set()
for y in range(0, s.height_in_pixels, 32):
    for x in range(0, s.width_in_pixels, 32):
        cols.add(px(root, x, y)); cols_o.add(px(ow, x, y))
print('root grid colours: %d %s; overlay grid colours: %d %s' % (len(cols), sorted(cols)[:6], len(cols_o), sorted(cols_o)[:6]))
root.composite_release_overlay_window()
for name, (w, x, colour) in wins.items():
    w.destroy()
d.sync()
EOF
xrun python3 "$P/dom0-or-test.py"
echo "-- compositor process and xfwm4 settings file"
ps -o pid,args -C xfwm4
grep -E 'use_compositing|unredirect|vblank|frame_opacity|show_popup_shadow' /home/user/.config/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml /etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfwm4.xml 2>&1 | head
grep -E '^(use_compositing|unredirect_overlays|vblank_mode)' /usr/share/xfwm4/defaults
