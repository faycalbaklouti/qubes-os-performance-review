# dom0 (user, DISPLAY=:0): functional check that the qube terminal window content reaches dom0 in each A/B slot
import sys, time, subprocess
from Xlib import display, X
T0 = float(sys.argv[1]); SLOT = 200
d = display.Display()
for i, name in enumerate(('installed', 'rebuilt-stock', 'rebuilt-patched')):
    t = T0 + i * SLOT + 150
    while time.time() < t: time.sleep(0.5)
    try:
        wid = int(subprocess.run(['xdotool', 'search', '--name', 'pbgui-ab'], capture_output=True, text=True).stdout.split()[0])
        w = d.create_resource_object('window', wid); g = w.get_geometry()
        img = w.get_image(0, 0, min(g.width, 400), min(g.height, 300), X.ZPixmap, 0xffffffff)
        px = set(img.data[j:j + 3] for j in range(0, len(img.data), 4))
        print(f'{name}: dom0 window 0x{wid:x} {g.width}x{g.height}, distinct colours in top-left 400x300: {len(px)}', flush=True)
    except Exception as e:
        print(f'{name}: no window / error {e!r}', flush=True)
