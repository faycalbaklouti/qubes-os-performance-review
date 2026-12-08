# dom0 side (user, DISPLAY=:0): poll one pixel of the qube window's dom0 copy during the latency phase.
import sys, time
from Xlib import display, X
T0 = float(sys.argv[1]); wid = int(sys.argv[2], 0)
st = [p for p in PH if p[0] == 'latency'][0][1]
d = display.Display(); w = d.create_resource_object('window', wid)
def until(t):
    dd = t - time.time()
    if dd > 0: time.sleep(dd)
until(T0 + st)
prev = None; ev = []
while time.time() < T0 + st + 24:
    try:
        img = w.get_image(35, 35, 1, 1, X.ZPixmap, 0xffffffff)
        px = int.from_bytes(img.data[:4], 'little') & 0xffffff
    except Exception as e:
        px = -1
    if px != prev:
        ev.append(f'pixel -> {px:06x} at T0+{time.time()-T0:.3f}'); prev = px
    time.sleep(0.005)
print('\n'.join(ev))
