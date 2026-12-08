#!/usr/bin/env python3
"""Real GTK tooltip machinery check (harness, not committed): a qui-domains
row label in a window under Xvfb, the pointer moved onto it with XTest.
Counts query-tooltip emissions and storage calls over 3 s, checks that the
tooltip window is shown with the storage line and that nothing re-queries in
a loop. Also checks the AdminVM row (no handler)."""
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from Xlib import X, display as xdisplay  # noqa: E402
from Xlib.ext import xtest  # noqa: E402

import qui.decorators  # noqa: E402
from qubesadmin.tests.mock_app import MockDispatcher, MockQube, MockQubes  # noqa: E402

qapp = MockQubes()
qapp._qubes["work"] = MockQube(name="work", qapp=qapp, usage=0.25)
qapp.update_vm_calls()
MockDispatcher(qapp)  # cache on, as in the widget


def run(vm_name):
    vm = qapp.domains[vm_name]
    qapp.actual_calls.clear()
    name = qui.decorators.DomainDecorator(vm).name()
    created_calls = [c[1] for c in qapp.actual_calls if c[1].startswith("admin.vm.volume")]
    queries = []
    name.label.connect("query-tooltip", lambda *a: queries.append(1) and False)
    win = Gtk.Window(type=Gtk.WindowType.POPUP)
    win.add(name)
    win.move(0, 0)
    win.show_all()
    for _ in range(50):
        Gtk.main_iteration_do(False)
        time.sleep(0.01)
    alloc = name.label.get_allocation()
    x, y = name.label.translate_coordinates(win, alloc.width // 2, alloc.height // 2)
    d = xdisplay.Display()
    xtest.fake_input(d, X.MotionNotify, x=0 + 200, y=0 + 200)
    d.sync()
    for _ in range(20):
        Gtk.main_iteration_do(False)
        time.sleep(0.01)
    qapp.actual_calls.clear()
    xtest.fake_input(d, X.MotionNotify, x=x, y=y)
    d.sync()
    end = time.monotonic() + 3.0
    while time.monotonic() < end:
        Gtk.main_iteration_do(False)
        time.sleep(0.002)
    tips = [w for w in Gtk.Window.list_toplevels()
            if w.get_visible() and w.get_type_hint() == Gdk.WindowTypeHint.TOOLTIP]
    hover_calls = [c[1] for c in qapp.actual_calls if c[1].startswith("admin.vm.volume")]
    print(f"{vm_name}: storage calls at row creation={len(created_calls)}, "
          f"query-tooltip emissions in 3 s={len(queries)}, storage calls while "
          f"hovering={len(hover_calls)}, tooltip window shown={bool(tips)}")
    print("   markup:", repr(name.label.get_tooltip_markup()))
    win.destroy()


run("work")
run("dom0")
