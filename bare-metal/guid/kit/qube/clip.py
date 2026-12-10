#!/usr/bin/python3
"""usage: clip.py set FILE [SECONDS] | clip.py get OUTFILE [SECONDS]

set: own the CLIPBOARD selection with the text of FILE for SECONDS (300), then exit.
get: write the CLIPBOARD text to OUTFILE and print its size; exit 1 if no text arrives within SECONDS (10).
Run as the user on the qube's display :0 (GTK3).
"""
import sys
import time

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, GLib, Gtk  # noqa: E402


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('set', 'get'):
        sys.exit(__doc__)
    cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    if sys.argv[1] == 'set':
        with open(sys.argv[2]) as f:
            data = f.read()
        cb.set_text(data, -1)
        print('OWNING CLIPBOARD %d bytes' % len(data.encode()), flush=True)
        GLib.timeout_add_seconds(int(sys.argv[3]) if len(sys.argv) > 3 else 300, Gtk.main_quit)
        Gtk.main()
        return
    end = time.monotonic() + (float(sys.argv[3]) if len(sys.argv) > 3 else 10.0)
    data = cb.wait_for_text()
    while not data:
        if time.monotonic() > end:
            sys.exit('NOCLIP no text in CLIPBOARD')
        time.sleep(0.2)
        data = cb.wait_for_text()
    with open(sys.argv[2], 'w') as f:
        f.write(data)
    print('GOT %d bytes' % len(data.encode()))


if __name__ == '__main__':
    main()
