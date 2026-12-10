#!/usr/bin/python3
"""usage: fakeguid.py QUBE TITLE STATEFILE      (dry run only)

Stands in for the dom0 windows of qubes-guid so xq.py can be tested under Xvfb: a 480x320 window at 50,60 painted
cc8800 with _QUBES_VMNAME=QUBE, WM_NAME=TITLE and WM_DELETE_WINDOW, plus a 24x24 window with _XEMBED_INFO (a docked
tray icon). Counts MotionNotify and KeyPress, records ConfigureNotify and WM_DELETE_WINDOW, and rewrites STATEFILE
(JSON) whenever the event queue is empty.
"""
import json
import os
import sys

from Xlib import X, Xatom, display

qube, title, path = sys.argv[1:4]
d = display.Display()
s = d.screen()
cmap = s.default_colormap
orange = cmap.alloc_color(0xcccc, 0x8888, 0x0000).pixel
grey = cmap.alloc_color(0x8080, 0x8080, 0x8080).pixel
vm_atom = d.intern_atom('_QUBES_VMNAME')
delete_atom = d.intern_atom('WM_DELETE_WINDOW')
mask = X.PointerMotionMask | X.KeyPressMask | X.StructureNotifyMask | X.ExposureMask
w = s.root.create_window(50, 60, 480, 320, 0, s.root_depth, X.InputOutput, X.CopyFromParent,
                         background_pixel=orange, event_mask=mask)
w.set_wm_name(title)
w.change_property(vm_atom, Xatom.STRING, 8, qube.encode())
w.set_wm_protocols([delete_atom])
w.map()
tray = s.root.create_window(990, 4, 24, 24, 0, s.root_depth, X.InputOutput, X.CopyFromParent, background_pixel=grey)
tray.set_wm_name('tray')
tray.change_property(vm_atom, Xatom.STRING, 8, qube.encode())
tray.change_property(d.intern_atom('_XEMBED_INFO'), d.intern_atom('_XEMBED_INFO'), 32, [0, 1])
tray.map()
d.sync()
state = {'motion': 0, 'keys': 0, 'conf': None, 'delete': 0, 'pid': os.getpid()}


def save():
    with open(path + '.tmp', 'w') as f:
        json.dump(state, f)
    os.replace(path + '.tmp', path)


save()
while True:
    e = d.next_event()
    if e.type == X.MotionNotify:
        state['motion'] += 1
    elif e.type == X.KeyPress:
        state['keys'] += 1
    elif e.type == X.ConfigureNotify and e.window.id == w.id:
        state['conf'] = [e.x, e.y, e.width, e.height]
    elif e.type == X.ClientMessage and e.data[1][0] == delete_atom:
        state['delete'] += 1
    if not d.pending_events():
        save()
