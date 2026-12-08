# dom0 (user, DISPLAY=:0): inject pointer motion over a window at a fixed rate with XTEST.
import sys, time
from Xlib import display, X
from Xlib.ext import xtest
wid = int(sys.argv[1], 0); rate = float(sys.argv[2]); dur = float(sys.argv[3])
d = display.Display(); w = d.create_resource_object('window', wid)
g = w.get_geometry(); t = w.translate_coords(d.screen().root, 0, 0)
ox, oy = -t.x, -t.y
n = 0; t0 = time.time(); nxt = t0
while time.time() - t0 < dur:
    x = ox + 100 + (n * 7) % (g.width - 200); y = oy + 100 + (n * 3) % (g.height - 200)
    xtest.fake_input(d, X.MotionNotify, x=x, y=y); d.flush(); n += 1
    nxt += 1.0 / rate; s = nxt - time.time()
    if s > 0: time.sleep(s)
print(f'injected {n} motions in {time.time()-t0:.1f}s over window at {ox},{oy} size {g.width}x{g.height}')
