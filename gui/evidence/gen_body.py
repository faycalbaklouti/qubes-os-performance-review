# qube side (user): synthetic damage generator using only ctypes + libX11.
import ctypes as C, time, sys, random
T0 = float(sys.argv[1])
x = C.CDLL('libX11.so.6')
x.XOpenDisplay.restype = C.c_void_p; x.XOpenDisplay.argtypes = [C.c_char_p]
dpy = x.XOpenDisplay(b':0'); assert dpy, 'no display'
x.XDefaultScreen.argtypes = [C.c_void_p]; scr = x.XDefaultScreen(dpy)
x.XRootWindow.restype = C.c_ulong; x.XRootWindow.argtypes = [C.c_void_p, C.c_int]
x.XCreateSimpleWindow.restype = C.c_ulong
x.XCreateSimpleWindow.argtypes = [C.c_void_p, C.c_ulong, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_uint, C.c_ulong, C.c_ulong]
x.XStoreName.argtypes = [C.c_void_p, C.c_ulong, C.c_char_p]
x.XMapWindow.argtypes = [C.c_void_p, C.c_ulong]
x.XDefaultGC.restype = C.c_void_p; x.XDefaultGC.argtypes = [C.c_void_p, C.c_int]
x.XSetForeground.argtypes = [C.c_void_p, C.c_void_p, C.c_ulong]
x.XFillRectangle.argtypes = [C.c_void_p, C.c_ulong, C.c_void_p, C.c_int, C.c_int, C.c_uint, C.c_uint]
x.XFlush.argtypes = [C.c_void_p]; x.XSync.argtypes = [C.c_void_p, C.c_int]
W, H = 800, 600
win = x.XCreateSimpleWindow(dpy, x.XRootWindow(dpy, scr), 100, 100, W, H, 0, 0, 0xffffff)
x.XStoreName(dpy, win, b'pbgui-probe'); x.XMapWindow(dpy, win); x.XSync(dpy, 0)
gc = x.XDefaultGC(dpy, scr)
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
log = []
rnd = random.Random(1)
for name, st, du, fps, nr, rw, rh in PH:
    until(T0 + st)
    if name == 'latency':
        for i, col in enumerate((0xff0000, 0x0000ff, 0x00ff00)):
            until(T0 + st + 2 + 8 * i)
            x.XSetForeground(dpy, gc, col); x.XFillRectangle(dpy, win, gc, 10, 10, 50, 50); x.XFlush(dpy)
            log.append(f'latency draw color={col:06x} at T0+{time.time()-T0:.3f}')
        continue
    if fps == 0: continue
    frames = 0; t = T0 + st
    while time.time() < T0 + st + du:
        col = rnd.randrange(0x1000000)
        x.XSetForeground(dpy, gc, col)
        for _ in range(nr):
            if nr == 1 and rw == W: px, py = 0, 0
            else: px, py = rnd.randrange(80, W - rw - 1), rnd.randrange(80, H - rh - 1)
            x.XFillRectangle(dpy, win, gc, px, py, rw, rh)
        x.XFlush(dpy); frames += 1
        t += 1.0 / fps; until(t)
    log.append(f'{name}: frames={frames} rects={frames*nr} ({frames*nr/du:.0f} rects/s)')
until(T0 + END)
print('\n'.join(log))
