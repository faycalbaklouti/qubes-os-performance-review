#!/usr/bin/python3
# usage: wintitle.py DISPLAY SUBSTRING -> title of the first top-level window whose name contains SUBSTRING
# Plain Xlib through ctypes, so it needs no extra package in the qube.
import ctypes as C
import sys

X = C.CDLL('libX11.so.6')
UL = C.c_ulong
X.XOpenDisplay.restype = C.c_void_p
X.XOpenDisplay.argtypes = [C.c_char_p]
X.XDefaultRootWindow.restype = UL
X.XDefaultRootWindow.argtypes = [C.c_void_p]
X.XQueryTree.argtypes = [C.c_void_p, UL, C.POINTER(UL), C.POINTER(UL), C.POINTER(C.POINTER(UL)), C.POINTER(C.c_uint)]
X.XInternAtom.restype = UL
X.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
X.XGetWindowProperty.argtypes = [C.c_void_p, UL, UL, C.c_long, C.c_long, C.c_int, UL, C.POINTER(UL),
                                 C.POINTER(C.c_int), C.POINTER(UL), C.POINTER(UL), C.POINTER(C.POINTER(C.c_ubyte))]
X.XFree.argtypes = [C.c_void_p]

d = X.XOpenDisplay(sys.argv[1].encode())
if not d:
    sys.exit('cannot open display %s' % sys.argv[1])
want = sys.argv[2].encode()
names = [X.XInternAtom(d, b'_NET_WM_NAME', 0), X.XInternAtom(d, b'WM_NAME', 0)]


def prop(w, atom):
    t, f, n, rest = UL(), C.c_int(), UL(), UL()
    data = C.POINTER(C.c_ubyte)()
    if X.XGetWindowProperty(d, w, atom, 0, 1024, 0, 0, C.byref(t), C.byref(f), C.byref(n), C.byref(rest),
                            C.byref(data)) != 0 or not data:
        return b''
    value = bytes(data[:n.value]) if f.value == 8 else b''
    X.XFree(data)
    return value


def children(w):
    root, parent, kids, n = UL(), UL(), C.POINTER(UL)(), C.c_uint()
    if not X.XQueryTree(d, w, C.byref(root), C.byref(parent), C.byref(kids), C.byref(n)):
        return []
    out = [kids[i] for i in range(n.value)]
    if kids:
        X.XFree(kids)
    return out


def find(w, depth):
    for c in children(w):
        for atom in names:
            title = prop(c, atom)
            if want in title:
                return title
        if depth > 1:
            found = find(c, depth - 1)
            if found:
                return found
    return None


title = find(X.XDefaultRootWindow(d), 3)
if title is None:
    sys.exit(1)
print(title.decode(errors='replace'))
