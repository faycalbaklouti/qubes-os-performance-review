#!/usr/bin/python3
# GTK3 status icon (XEMBED tray icon) with a known two-colour image: left half grey 0x808080, right half white-ish 0xe0e0e0
import gi, sys
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GdkPixbuf, GLib
import warnings; warnings.simplefilter("ignore")
pb = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 48, 48)
pb.fill(0x808080ff)
right = pb.new_subpixbuf(24, 0, 24, 48); right.fill(0xe0e0e0ff)
icon = Gtk.StatusIcon.new_from_pixbuf(pb); icon.set_visible(True)
GLib.timeout_add_seconds(int(sys.argv[1]) if len(sys.argv) > 1 else 600, Gtk.main_quit)
Gtk.main()
