# keep top-level windows redirected (like the GUI agent does), so windows get composite backing pixmaps
import ctypes as C, time
x = C.CDLL('libX11.so.6'); xc = C.CDLL('libXcomposite.so.1')
x.XOpenDisplay.restype = C.c_void_p; x.XOpenDisplay.argtypes = [C.c_char_p]
d = x.XOpenDisplay(None); assert d
x.XDefaultRootWindow.restype = C.c_ulong; x.XDefaultRootWindow.argtypes = [C.c_void_p]
xc.XCompositeRedirectSubwindows.argtypes = [C.c_void_p, C.c_ulong, C.c_int]
x.XSync.argtypes = [C.c_void_p, C.c_int]
xc.XCompositeRedirectSubwindows(d, x.XDefaultRootWindow(d), 1); x.XSync(d, 0)
time.sleep(100000)
