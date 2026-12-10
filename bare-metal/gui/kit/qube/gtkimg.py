#!/usr/bin/python3
# GTK3 image-heavy repaint load: a fixed-size window whose whole area is repainted with image content at
# a fixed frame rate (GTK3 paints each frame into a new pixmap the size of the repainted area).
# Writes the number of frames drawn to --frames-file once per second.
import argparse
import os
import random

import cairo
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import GLib, Gtk  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--title', default='perf2bm-gtkimg')
ap.add_argument('--size', default='960x600')
ap.add_argument('--fps', type=int, default=30)
ap.add_argument('--frames-file', required=True)
ap.add_argument('--max-seconds', type=int, default=7200)
args = ap.parse_args()
width, height = (int(v) for v in args.size.split('x'))

TILE = 256
noise = bytearray(random.Random(12345).randbytes(TILE * TILE * 4))
tile = cairo.ImageSurface.create_for_data(noise, cairo.FORMAT_RGB24, TILE, TILE, TILE * 4)
frames = 0


def draw(_area, cr):
    global frames
    cr.set_source_surface(tile, -((frames * 8) % TILE), 0)
    cr.get_source().set_extend(cairo.EXTEND_REPEAT)
    cr.paint()
    cr.set_source_rgb(1, 1, 1)
    cr.set_font_size(28)
    cr.move_to(20, 40)
    cr.show_text('perf2bm gtkimg frame %d' % frames)
    frames += 1
    return False


def tick():
    area.queue_draw()
    return True


def save_frames():
    tmp = args.frames_file + '.tmp'
    with open(tmp, 'w') as f:
        f.write('%d\n' % frames)
    os.replace(tmp, args.frames_file)
    return True


win = Gtk.Window(title=args.title)
win.set_default_size(width, height)
win.set_resizable(False)
area = Gtk.DrawingArea()
area.set_size_request(width, height)
area.connect('draw', draw)
win.add(area)
win.connect('destroy', Gtk.main_quit)
win.show_all()
GLib.timeout_add(max(1, round(1000 / args.fps)), tick)
GLib.timeout_add(1000, save_frames)
GLib.timeout_add_seconds(args.max_seconds, Gtk.main_quit)
Gtk.main()
