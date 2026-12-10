#!/usr/bin/env python3
"""Dry run of kit/dom0/p2f-xwatch.py on a test X server (Xvfb).

Creates windows that carry _QUBES_VMNAME, as qubes-guid does, and checks what
the watcher reports: the right qube, others ignored, and a timeout when no
window matches. With --wait-for-wm it first waits until a window manager
reparents new windows, so the frame-descendant search is exercised.
"""
import argparse
import ctypes
import ctypes.util
import json
import os
import subprocess
import sys
import time

WATCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'kit', 'dom0', 'p2f-xwatch.py')
XA_STRING, XA_WM_NAME = 31, 39

x = ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
x.XOpenDisplay.restype = ctypes.c_void_p
x.XOpenDisplay.argtypes = [ctypes.c_char_p]
x.XDefaultRootWindow.restype = ctypes.c_ulong
x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x.XCreateSimpleWindow.restype = ctypes.c_ulong
x.XCreateSimpleWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_ulong]
x.XInternAtom.restype = ctypes.c_ulong
x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                              ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
x.XMapWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XDestroyWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XFlush.argtypes = [ctypes.c_void_p]
x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
x.XQueryTree.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong),
                         ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ulong)),
                         ctypes.POINTER(ctypes.c_uint)]

display = x.XOpenDisplay(None)
if not display:
    sys.exit('cannot open DISPLAY=%s' % os.environ.get('DISPLAY'))
root = x.XDefaultRootWindow(display)
vmname_atom = x.XInternAtom(display, b'_QUBES_VMNAME', 0)


def make_window(vmname, title=b'probe'):
    win = x.XCreateSimpleWindow(display, root, 10, 10, 200, 100, 0, 0, 0)
    if vmname:
        x.XChangeProperty(display, win, vmname_atom, XA_STRING, 8, 0, vmname.encode(), len(vmname))
    x.XChangeProperty(display, win, XA_WM_NAME, XA_STRING, 8, 0, title, len(title))
    x.XMapWindow(display, win)
    x.XFlush(display)
    return win


def parent_of(win):
    rt, parent = ctypes.c_ulong(), ctypes.c_ulong()
    kids, n = ctypes.POINTER(ctypes.c_ulong)(), ctypes.c_uint()
    x.XQueryTree(display, win, ctypes.byref(rt), ctypes.byref(parent), ctypes.byref(kids), ctypes.byref(n))
    return parent.value


def wait_for_wm(timeout=10.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        win = make_window(None, b'wm-check')
        x.XSync(display, 0)
        check_until = time.monotonic() + 1.0
        while time.monotonic() < check_until:
            if parent_of(win) != root:
                x.XDestroyWindow(display, win)
                x.XSync(display, 0)
                return True
            time.sleep(0.05)
        x.XDestroyWindow(display, win)
    return False


def run_case(name, regex, windows, expect_vm, timeout=4.0):
    proc = subprocess.Popen([sys.executable, WATCH, '--vm-regex', regex, '--timeout', str(timeout)],
                            stdout=subprocess.PIPE, text=True)
    ready = json.loads(proc.stdout.readline())
    assert ready['event'] == 'ready', ready
    t_mapped = None
    created = []
    for vmname in windows:
        created.append(make_window(vmname))
        if vmname == expect_vm:
            t_mapped = time.time()
    result = json.loads(proc.stdout.readline())
    rc = proc.wait(timeout=timeout + 5)
    for win in created:
        x.XDestroyWindow(display, win)
    x.XSync(display, 0)
    if expect_vm is None:
        ok = result['event'] == 'timeout' and rc == 2
        detail = 'timeout, rc %d' % rc
    else:
        latency = result.get('t', 0) - (t_mapped or 0)
        ok = result['event'] == 'map' and result.get('vm') == expect_vm and rc == 0 and -0.05 < latency < 0.5
        detail = 'vm=%s latency=%.4f s rc=%d ignored=%s mapped=%s window=%s' % (
            result.get('vm'), latency, rc, result.get('ignored'), result.get('mapped'), result.get('window'))
    print('%s %s: %s' % ('ok  ' if ok else 'FAIL', name, detail))
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--label', default='')
    ap.add_argument('--wait-for-wm', action='store_true')
    args = ap.parse_args()
    if args.wait_for_wm and not wait_for_wm():
        print('FAIL %s: window manager never reparented a window' % args.label)
        return 1
    cases = [
        ('match', '^p2f-app-a$', ['p2f-app-a'], 'p2f-app-a'),
        ('other qube first', '^p2f-app-b$', ['p2f-app-a', 'p2f-app-b'], 'p2f-app-b'),
        ('dom0 window first', '^disp[0-9]+$', [None, 'disp1234'], 'disp1234'),
        ('no match -> timeout', '^p2f-app-a$', ['sys-net', None], None),
    ]
    results = [run_case('%s/%s' % (args.label, n), r, w, e) for n, r, w, e in cases]
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main())
