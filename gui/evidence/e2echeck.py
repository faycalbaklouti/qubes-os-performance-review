# dom0 (user): wait for the qube window "pbgui-e2e", then check its dom0 copy has real content twice, 2 s apart
import time, subprocess
from Xlib import display, X
d = display.Display(); t0 = time.time(); wid = None
while time.time() - t0 < 600 and not wid:
    out = subprocess.run(['xdotool', 'search', '--name', 'pbgui-e2e'], capture_output=True, text=True).stdout.split()
    wid = int(out[0]) if out else None
    if not wid: time.sleep(3)
if not wid:
    print('window never appeared'); raise SystemExit
time.sleep(15)
w = d.create_resource_object('window', wid); g = w.get_geometry()
for i in range(2):
    img = w.get_image(0, 0, min(g.width, 600), min(g.height, 400), X.ZPixmap, 0xffffffff)
    px = set(img.data[j:j + 3] for j in range(0, len(img.data), 4))
    print(f'dom0 window 0x{wid:x} {g.width}x{g.height}: distinct colours in top-left 600x400 = {len(px)}, hash={hash(img.data) & 0xffffffff:08x}', flush=True)
    time.sleep(2)
