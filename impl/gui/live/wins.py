#!/usr/bin/python3
# Throwaway-qube test client: creates every window kind whose contents the GUI agent dumps to dom0.
# Pure Xlib through ctypes; each window has a distinct solid colour so dom0 can check what it displays.
import ctypes as C, time, sys
X = C.CDLL("libX11.so.6"); XE = C.CDLL("libXext.so.6")
UL = C.c_ulong
class SWA(C.Structure):
    _fields_ = [("background_pixmap", UL), ("background_pixel", UL), ("border_pixmap", UL), ("border_pixel", UL),
                ("bit_gravity", C.c_int), ("win_gravity", C.c_int), ("backing_store", C.c_int), ("backing_planes", UL),
                ("backing_pixel", UL), ("save_under", C.c_int), ("event_mask", C.c_long), ("do_not_propagate_mask", C.c_long),
                ("override_redirect", C.c_int), ("colormap", UL), ("cursor", UL)]
class VI(C.Structure):
    _fields_ = [("visual", C.c_void_p), ("visualid", UL), ("screen", C.c_int), ("depth", C.c_int), ("klass", C.c_int),
                ("red_mask", UL), ("green_mask", UL), ("blue_mask", UL), ("colormap_size", C.c_int), ("bits_per_rgb", C.c_int)]
class CM(C.Structure):
    _fields_ = [("type", C.c_int), ("serial", UL), ("send_event", C.c_int), ("display", C.c_void_p), ("window", UL),
                ("message_type", UL), ("format", C.c_int), ("l", C.c_long * 5), ("pad", C.c_long * 14)]
class XRect(C.Structure):
    _fields_ = [("x", C.c_short), ("y", C.c_short), ("w", C.c_ushort), ("h", C.c_ushort)]
X.XOpenDisplay.restype = C.c_void_p; X.XOpenDisplay.argtypes = [C.c_char_p]
X.XDefaultRootWindow.restype = UL; X.XDefaultRootWindow.argtypes = [C.c_void_p]
X.XDefaultScreen.argtypes = [C.c_void_p]
X.XCreateWindow.restype = UL
X.XCreateWindow.argtypes = [C.c_void_p, UL, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_uint, C.c_int, C.c_uint, C.c_void_p, UL, C.POINTER(SWA)]
X.XMatchVisualInfo.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.POINTER(VI)]
X.XCreateColormap.restype = UL; X.XCreateColormap.argtypes = [C.c_void_p, UL, C.c_void_p, C.c_int]
for f in ("XMapWindow", "XUnmapWindow", "XMapRaised"): getattr(X, f).argtypes = [C.c_void_p, UL]
X.XStoreName.argtypes = [C.c_void_p, UL, C.c_char_p]
X.XResizeWindow.argtypes = [C.c_void_p, UL, C.c_uint, C.c_uint]
X.XSync.argtypes = [C.c_void_p, C.c_int]
X.XInternAtom.restype = UL; X.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
X.XGetSelectionOwner.restype = UL; X.XGetSelectionOwner.argtypes = [C.c_void_p, UL]
X.XSendEvent.argtypes = [C.c_void_p, UL, C.c_int, C.c_long, C.c_void_p]
X.XCreatePixmap.restype = UL; X.XCreatePixmap.argtypes = [C.c_void_p, UL, C.c_uint, C.c_uint, C.c_uint]
X.XCreateGC.restype = C.c_void_p; X.XCreateGC.argtypes = [C.c_void_p, UL, UL, C.c_void_p]
X.XSetForeground.argtypes = [C.c_void_p, C.c_void_p, UL]
X.XFillRectangle.argtypes = [C.c_void_p, UL, C.c_void_p, C.c_int, C.c_int, C.c_uint, C.c_uint]
X.XCopyArea.argtypes = [C.c_void_p, UL, UL, C.c_void_p, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_int, C.c_int]
X.XFreePixmap.argtypes = [C.c_void_p, UL]
XE.XShapeCombineRectangles.argtypes = [C.c_void_p, UL, C.c_int, C.c_int, C.c_int, C.POINTER(XRect), C.c_int, C.c_int, C.c_int]
d = X.XOpenDisplay(None); assert d
root = X.XDefaultRootWindow(d); scr = X.XDefaultScreen(d)
CWBackPixel, CWBorderPixel, CWOverrideRedirect, CWColormap = 1 << 1, 1 << 3, 1 << 9, 1 << 13
def win(name, x, y, w, h, colour, override=0, depth=0, visual=None, cmap=0):
    a = SWA(); a.background_pixel = colour; a.border_pixel = 0; a.override_redirect = override; a.colormap = cmap
    mask = CWBackPixel | CWBorderPixel | CWOverrideRedirect | (CWColormap if cmap else 0)
    wid = X.XCreateWindow(d, root, x, y, w, h, 0, depth, 1, visual, mask, C.byref(a))
    X.XStoreName(d, wid, name); return wid
def step(msg): X.XSync(d, 0); print(msg, flush=True); time.sleep(2)
# 1. normal depth-24 window: create, map, resize bigger (new backing pixmap), unmap/map again
w1 = win(b"pbv-normal", 40, 40, 300, 200, 0x11aa33); X.XMapWindow(d, w1); step("normal mapped 0x%x" % w1)
X.XResizeWindow(d, w1, 520, 340); step("normal resized 520x340")
X.XUnmapWindow(d, w1); step("normal unmapped"); X.XMapWindow(d, w1); step("normal remapped")
# client pixmap (usage hint 0: NOT granted with the patch) copied into the window, as toolkits do
pm = X.XCreatePixmap(d, w1, 64, 64, 24); gc = X.XCreateGC(d, pm, 0, None)
X.XSetForeground(d, gc, 0x3355ff); X.XFillRectangle(d, pm, gc, 0, 0, 64, 64)
X.XCopyArea(d, pm, w1, gc, 0, 0, 64, 64, 100, 100); X.XFreePixmap(d, pm); step("client pixmap copied into normal window")
# 2. ARGB depth-32 window (own composite pixmap even without the agent redirect)
vi = VI()
if X.XMatchVisualInfo(d, scr, 32, 4, C.byref(vi)):
    cm = X.XCreateColormap(d, root, vi.visual, 0)
    w2 = win(b"pbv-argb32", 600, 40, 260, 180, 0xff2266cc, depth=32, visual=vi.visual, cmap=cm); X.XMapWindow(d, w2)
    step("argb32 mapped 0x%x" % w2); X.XResizeWindow(d, w2, 300, 220); step("argb32 resized 300x220")
else: print("NO depth-32 visual", flush=True)
# 3. override-redirect window (menus, tooltips), then resized
w3 = win(b"pbv-override", 40, 440, 200, 100, 0xcc8800, override=1); X.XMapRaised(d, w3); step("override-redirect mapped 0x%x" % w3)
X.XResizeWindow(d, w3, 240, 140); step("override-redirect resized 240x140")
# 4. shaped window
w4 = win(b"pbv-shaped", 600, 440, 240, 160, 0x9933cc); r = (XRect * 2)(XRect(0, 0, 240, 80), XRect(60, 80, 120, 80))
XE.XShapeCombineRectangles(d, w4, 0, 0, 0, r, 2, 0, 0); X.XMapWindow(d, w4); step("shaped mapped 0x%x" % w4)
# 5. tray icon through the XEMBED system tray protocol (the GUI agent owns the selection)
tray = X.XGetSelectionOwner(d, X.XInternAtom(d, b"_NET_SYSTEM_TRAY_S%d" % scr, 0))
if tray:
    w5 = win(b"pbv-tray", 0, 0, 24, 24, 0x808080)
    ev = CM(); ev.type = 33; ev.window = tray; ev.message_type = X.XInternAtom(d, b"_NET_SYSTEM_TRAY_OPCODE", 0); ev.format = 32
    ev.l[0] = 0; ev.l[1] = 0; ev.l[2] = w5
    X.XSendEvent(d, tray, 0, 0, C.byref(ev)); X.XSync(d, 0); time.sleep(1); X.XMapWindow(d, w5); step("tray icon docked 0x%x (tray owner 0x%x)" % (w5, tray))
else: print("NO tray selection owner", flush=True)
print("READY", flush=True)
time.sleep(int(sys.argv[1]) if len(sys.argv) > 1 else 900)
