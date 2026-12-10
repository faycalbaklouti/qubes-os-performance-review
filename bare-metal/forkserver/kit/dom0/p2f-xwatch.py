#!/usr/bin/python3
"""Report when a window of a matching qube is mapped on the dom0 X server.

Prints JSON lines: {"event": "ready"} once the watch is armed, then one of
{"event": "map", "t": <dom0 time.time()>, "vm": ...} or {"event": "timeout"}.
--check only tests that the display opens. Uses libX11 through ctypes, so it
needs nothing that dom0 does not already have.
"""
import argparse
import ctypes
import ctypes.util
import json
import re
import select
import sys
import time

MAP_NOTIFY = 19
SUBSTRUCTURE_NOTIFY_MASK = 1 << 19
ANY_PROPERTY_TYPE = 0
XA_WM_NAME = 39


class XAnyEvent(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong),
                ('send_event', ctypes.c_int), ('display', ctypes.c_void_p),
                ('window', ctypes.c_ulong)]


class XMapEvent(ctypes.Structure):
    _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong),
                ('send_event', ctypes.c_int), ('display', ctypes.c_void_p),
                ('event', ctypes.c_ulong), ('window', ctypes.c_ulong),
                ('override_redirect', ctypes.c_int)]


class XEvent(ctypes.Union):
    _fields_ = [('type', ctypes.c_int), ('xany', XAnyEvent),
                ('xmap', XMapEvent), ('pad', ctypes.c_long * 24)]


ERROR_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
ULONG_P = ctypes.POINTER(ctypes.c_ulong)


def load_xlib():
    x = ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
    x.XOpenDisplay.restype = ctypes.c_void_p
    x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XDefaultRootWindow.restype = ctypes.c_ulong
    x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
    x.XInternAtom.restype = ctypes.c_ulong
    x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
    x.XSelectInput.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_long]
    x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
    x.XPending.argtypes = [ctypes.c_void_p]
    x.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(XEvent)]
    x.XConnectionNumber.argtypes = [ctypes.c_void_p]
    x.XGetWindowProperty.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_long,
        ctypes.c_long, ctypes.c_int, ctypes.c_ulong, ULONG_P,
        ctypes.POINTER(ctypes.c_int), ULONG_P, ULONG_P,
        ctypes.POINTER(ctypes.c_void_p)]
    x.XQueryTree.argtypes = [
        ctypes.c_void_p, ctypes.c_ulong, ULONG_P, ULONG_P,
        ctypes.POINTER(ULONG_P), ctypes.POINTER(ctypes.c_uint)]
    x.XFree.argtypes = [ctypes.c_void_p]
    x.XSetErrorHandler.argtypes = [ERROR_HANDLER]
    x.XSetErrorHandler.restype = ctypes.c_void_p
    return x


class Windows:
    def __init__(self, xlib, display):
        self.x = xlib
        self.d = display
        self.vmname = xlib.XInternAtom(display, b'_QUBES_VMNAME', 0)
        self.net_wm_name = xlib.XInternAtom(display, b'_NET_WM_NAME', 0)

    def text_property(self, win, atom):
        rtype, rfmt = ctypes.c_ulong(), ctypes.c_int()
        nitems, after, data = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_void_p()
        status = self.x.XGetWindowProperty(
            self.d, win, atom, 0, 1024, 0, ANY_PROPERTY_TYPE,
            ctypes.byref(rtype), ctypes.byref(rfmt), ctypes.byref(nitems),
            ctypes.byref(after), ctypes.byref(data))
        if status != 0 or not data.value:
            return None
        try:
            if rfmt.value != 8:
                return None
            return ctypes.string_at(data.value, nitems.value).decode('utf-8', 'replace')
        finally:
            self.x.XFree(data)

    def children(self, win):
        root, parent = ctypes.c_ulong(), ctypes.c_ulong()
        kids, count = ULONG_P(), ctypes.c_uint()
        if not self.x.XQueryTree(self.d, win, ctypes.byref(root), ctypes.byref(parent),
                                 ctypes.byref(kids), ctypes.byref(count)):
            return []
        try:
            return [kids[i] for i in range(count.value)]
        finally:
            if kids:
                self.x.XFree(ctypes.cast(kids, ctypes.c_void_p))

    def find_qube_window(self, win, depth=3):
        """The window itself or a descendant (window manager frame) carrying _QUBES_VMNAME."""
        name = self.text_property(win, self.vmname)
        if name:
            return win, name
        if depth == 0:
            return None
        for child in self.children(win):
            hit = self.find_qube_window(child, depth - 1)
            if hit:
                return hit
        return None


def emit(**fields):
    print(json.dumps(fields), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--vm-regex', default='.', help='regex for _QUBES_VMNAME')
    ap.add_argument('--timeout', type=float, default=120.0)
    ap.add_argument('--check', action='store_true', help='only test that the display opens')
    args = ap.parse_args()

    xlib = load_xlib()
    display = xlib.XOpenDisplay(None)
    if not display:
        emit(event='error', error='cannot open display')
        return 3
    if args.check:
        emit(event='ok')
        return 0
    ignore_errors = ERROR_HANDLER(lambda _display, _error: 0)
    xlib.XSetErrorHandler(ignore_errors)
    wanted = re.compile(args.vm_regex)
    windows = Windows(xlib, display)
    xlib.XSelectInput(display, xlib.XDefaultRootWindow(display), SUBSTRUCTURE_NOTIFY_MASK)
    xlib.XSync(display, 0)
    emit(event='ready', t=time.time())

    fd = xlib.XConnectionNumber(display)
    deadline = time.monotonic() + args.timeout
    event = XEvent()
    ignored = []
    while True:
        while xlib.XPending(display):
            xlib.XNextEvent(display, ctypes.byref(event))
            t = time.time()
            if event.type != MAP_NOTIFY:
                continue
            hit = windows.find_qube_window(event.xmap.window)
            if not hit:
                continue
            win, vm = hit
            if not wanted.search(vm):
                ignored.append(vm)
                continue
            title = (windows.text_property(win, windows.net_wm_name)
                     or windows.text_property(win, XA_WM_NAME) or '')
            emit(event='map', t=t, vm=vm, window=hex(win), mapped=hex(event.xmap.window),
                 override_redirect=bool(event.xmap.override_redirect),
                 title=title[:120], ignored=ignored[:20])
            return 0
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            emit(event='timeout', t=time.time(), ignored=ignored[:20])
            return 2
        select.select([fd], [], [], min(remaining, 1.0))


if __name__ == '__main__':
    sys.exit(main())
