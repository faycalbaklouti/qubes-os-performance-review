#!/usr/bin/python3
"""usage: evwin.py TITLE DIR [--size WxH] [--colour RRGGBB] [--max-seconds N]

GTK3 test window of the guid kit, run as the user on the qube's display :0. It fills itself with one colour and
counts what reaches it through the GUI agent: pointer motion (GDK motion compression off; each event is also
logged as 'monotonic-seconds x y' to DIR/motion.log), key presses, configure events (position and size) and
close requests. DIR/state.json is rewritten every 0.2 s. Commands are read from DIR/cmd, one per line, and the
file is removed after reading: 'resize W H', 'move X Y', 'quit'.
"""
import argparse
import json
import os
import time

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('title')
ap.add_argument('dir')
ap.add_argument('--size', default='480x320')
ap.add_argument('--colour', default='cc8800')
ap.add_argument('--max-seconds', type=int, default=3600)
args = ap.parse_args()
os.makedirs(args.dir, exist_ok=True)
width, height = (int(v) for v in args.size.split('x'))
rgb = tuple(int(args.colour[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
state = {'title': args.title, 'pid': os.getpid(), 'started': time.monotonic(), 'motion': 0, 'keys': 0,
         'configure': 0, 'conf': None, 'delete': 0, 'focus_in': 0, 'first_motion': None, 'last_motion': None,
         'commands': 0}
motion_log = open(os.path.join(args.dir, 'motion.log'), 'a')


def save():
    state['now'] = time.monotonic()
    motion_log.flush()
    tmp = os.path.join(args.dir, 'state.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(state, f)
    os.replace(tmp, os.path.join(args.dir, 'state.json'))
    return True


def on_motion(_widget, ev):
    now = time.monotonic()
    state['motion'] += 1
    if state['first_motion'] is None:
        state['first_motion'] = now
    state['last_motion'] = now
    motion_log.write('%.6f %d %d\n' % (now, int(ev.x), int(ev.y)))
    return True


def on_key(_widget, _ev):
    state['keys'] += 1
    return True


def on_configure(_widget, ev):
    state['configure'] += 1
    state['conf'] = [ev.x, ev.y, ev.width, ev.height]
    return False


def on_focus(_widget, _ev):
    state['focus_in'] += 1
    return False


def on_delete(_widget, _ev):
    state['delete'] += 1
    save()
    Gtk.main_quit()
    return False


def on_draw(_widget, cr):
    cr.set_source_rgb(*rgb)
    cr.paint()
    return False


def poll_commands():
    path = os.path.join(args.dir, 'cmd')
    if os.path.exists(path):
        with open(path) as f:
            lines = f.read().splitlines()
        os.remove(path)
        for line in lines:
            parts = line.split()
            if not parts:
                continue
            state['commands'] += 1
            if parts[0] == 'resize':
                win.resize(int(parts[1]), int(parts[2]))
            elif parts[0] == 'move':
                win.move(int(parts[1]), int(parts[2]))
            elif parts[0] == 'quit':
                save()
                Gtk.main_quit()
    return True


win = Gtk.Window(title=args.title)
win.set_default_size(width, height)
area = Gtk.DrawingArea()
area.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
area.connect('draw', on_draw)
area.connect('motion-notify-event', on_motion)
win.add(area)
win.add_events(Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.FOCUS_CHANGE_MASK)
win.connect('key-press-event', on_key)
win.connect('configure-event', on_configure)
win.connect('focus-in-event', on_focus)
win.connect('delete-event', on_delete)
win.show_all()
for gdk_window in (win.get_window(), area.get_window()):
    gdk_window.set_event_compression(False)
GLib.timeout_add(200, save)
GLib.timeout_add(100, poll_commands)
GLib.timeout_add_seconds(args.max_seconds, Gtk.main_quit)
save()
Gtk.main()
save()
