#!/usr/bin/python3
"""Replay a `qubes-vm-update --just-print-progress` stderr stream into a GTK3
TreeView/ListStore set up like the Qubes Update GUI progress page, using a copy
of ProgressPage.handle_err_line() (GLib.idle_add per progress line), and
measure the CPU time the GUI process needs to consume it.
Usage: xvfb-run python3 bench_gui.py LINES_FILE N
"""
import re
import sys
import time
import resource
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib  # noqa: E402

lines = open(sys.argv[1], "rb").read().splitlines(keepends=True)
n = int(sys.argv[2])
names = ["qube%02d" % i for i in range(n)]

store = Gtk.ListStore(str, int, str)
for name in names:
    store.append([name, 0, "in progress"])
total_store = Gtk.ListStore(int)
total_store.append([0])
total_row = total_store[-1]

win = Gtk.Window()
box = Gtk.VBox()
tv_total = Gtk.TreeView(model=total_store)
r = Gtk.CellRendererProgress()
tv_total.append_column(Gtk.TreeViewColumn("total", r, value=0))
tv = Gtk.TreeView(model=store)
tv.append_column(Gtk.TreeViewColumn("name", Gtk.CellRendererText(), text=0))
tv.append_column(Gtk.TreeViewColumn("progress", Gtk.CellRendererProgress(),
                                    value=1))
tv.append_column(Gtk.TreeViewColumn("status", Gtk.CellRendererText(), text=2))
box.pack_start(tv_total, False, False, 0)
box.pack_start(tv, True, True, 0)
win.add(box)
win.set_default_size(600, 400)
win.show_all()


class Row:
    def __init__(self, raw):
        self.raw_row = raw

    def get_update_progress(self):
        return self.raw_row[1]

    def set_update_progress(self, progress):
        self.raw_row[1] = progress

    def set_status(self, status):
        self.raw_row[2] = status


rows = {name: Row(store[i]) for i, name in enumerate(names)}


def set_total_progress(progress):
    total_row[0] = progress


def _sanitize_line(untrusted_line):
    ansi_escape = re.compile(r"(\x9B|\x1B\[)[0-?]*[ -/]*[@-~]")
    return ansi_escape.sub("", untrusted_line.decode())


def handle_err_line(untrusted_line):
    # copy of qui/updater/progress_page.py ProgressPage.handle_err_line
    line = _sanitize_line(untrusted_line)
    try:
        name, status, info = line.split()
        if status == "updating":
            progress = int(float(info))
            GLib.idle_add(rows[name].set_update_progress, progress)
            total_progress = sum(
                row.get_update_progress() for row in rows.values()
            ) / len(rows)
            GLib.idle_add(set_total_progress, total_progress)
    except ValueError:
        return
    try:
        if status == "done":
            GLib.idle_add(rows[name].set_update_progress, 100)
            GLib.idle_add(rows[name].set_status, info)
    except KeyError:
        return


pos = 0
BATCH = 200
t0 = time.monotonic()
c0 = time.process_time()


def feed():
    # stands in for the asyncio readline() loop; feeds lines as fast as the
    # main loop allows
    global pos
    for ln in lines[pos:pos + BATCH]:
        handle_err_line(ln)
    pos += BATCH
    if pos >= len(lines):
        GLib.idle_add(finish, priority=GLib.PRIORITY_DEFAULT_IDLE + 20)
        return False
    return True


def finish():
    c1 = time.process_time()
    t1 = time.monotonic()
    print(f"{sys.argv[1]}: lines={len(lines)} gui_cpu={c1-c0:.2f}s "
          f"wall={t1-t0:.2f}s maxrss={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f}MiB",
          flush=True)
    Gtk.main_quit()
    return False


GLib.idle_add(feed, priority=GLib.PRIORITY_DEFAULT_IDLE + 10)
Gtk.main()
