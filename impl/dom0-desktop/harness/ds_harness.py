#!/usr/bin/env python3
"""Behavioural harness for qui/tray/disk_space.py (not committed upstream).

Runs the widget code of whatever tree is first on PYTHONPATH against the
qubesadmin mock app (no qubesd), with the same scenario for the unmodified
upstream widget (DiskSpace() creating its own Qubes(), Gtk.main() in the
constructor) and the patched one (DiskSpace(qubes_app, dispatcher)).

Prints:
  1. frozen list: is a qube that qubesd lists only after the widget started
     checked on the next tick (after the 'domain-add' event, if the widget
     has an events dispatcher to receive it)?
  2. real GLib timer: how often the tick runs in 1 s at a 20 ms interval
     when every qubesd call fails with QubesDaemonCommunicationError
  3. Admin API calls per steady-state tick, by method
"""
import collections
import inspect
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib  # noqa: E402

import qui.tray.disk_space as ds  # noqa: E402
from qubesadmin import exc  # noqa: E402
from qubesadmin.tests.mock_app import (  # noqa: E402
    MockDispatcher,
    MockQube,
    MockQubes,
)

LIST_CALL = ("dom0", "admin.vm.List", None, None)
PATCHED = "qubes_app" in inspect.signature(ds.DiskSpace.__init__).parameters
print("tree:", ds.__file__, "| constructor:", "patched" if PATCHED else "upstream")

ds.DiskSpace.register = lambda self: True
ds.DiskSpace.send_notification = lambda self, _id, n: None
ds.Gtk.main = lambda: None  # upstream runs Gtk.main() inside __init__
TIMERS = []
ds.GObject.timeout_add_seconds = lambda _s, cb: TIMERS.append(cb) or 1


def make_qapp():
    qapp = MockQubes()
    for pool in ["linux-kernel", "lvm", "file", "vm-pool"]:
        qapp.expected_calls[("dom0", "admin.pool.Info", pool, None)] = (
            b"0\x00driver=" + pool.encode() + b"\n"
        )
    return qapp


def make_widget(qapp):
    TIMERS.clear()
    if PATCHED:
        dispatcher = MockDispatcher(qapp)
        return ds.DiskSpace(qapp, dispatcher), dispatcher
    ds.Qubes = lambda: qapp
    return ds.DiskSpace(), None


# 1. frozen list
qapp = make_qapp()
start_list = qapp.expected_calls[LIST_CALL]
MockQube(name="new-qube", qapp=qapp, running=True, usage=0.95,
         features={"disk-space-not-notify": None})
new_list = qapp.expected_calls[LIST_CALL]
qapp.expected_calls[LIST_CALL] = start_list
widget, dispatcher = make_widget(qapp)
qapp.expected_calls[LIST_CALL] = new_list   # qubesd now lists new-qube
if dispatcher:
    dispatcher.handle(None, "domain-add", vm="new-qube")
qapp.actual_calls.clear()
TIMERS[0]()
print("1. new qube checked on next tick:",
      sorted(vm.name for vm in widget.vms_warned) == ["new-qube"],
      "| warned:", sorted(vm.name for vm in widget.vms_warned),
      "| admin.vm.List calls in tick:",
      sum(1 for c in qapp.actual_calls if c[1] == "admin.vm.List"),
      "| calls for new-qube:",
      sum(1 for c in qapp.actual_calls if c[0] == "new-qube"))

# 2. real GLib timer while qubesd is down
qapp = make_qapp()
widget, _ = make_widget(qapp)
runs = []
orig = TIMERS[0]


def counted():
    runs.append(1)
    return orig()


def qubesd_down(*_a, **_k):
    raise exc.QubesDaemonCommunicationError(
        "Failed to connect to qubesd service: [Errno 2] No such file")


qapp.qubesd_call = qubesd_down
GLib.timeout_add(20, counted)
ctx = GLib.MainContext.default()
end = time.monotonic() + 1.0
while time.monotonic() < end:
    ctx.iteration(False)
    time.sleep(0.002)
del qapp.qubesd_call
print("2. ticks run in 1 s with qubesd down (20 ms interval):", len(runs))
sys.stdout.flush()

# 3. calls per steady-state tick
qapp = make_qapp()
qapp._qubes["sys-net"].features["disk-space-not-notify"] = None
qapp.update_vm_calls()
widget, _ = make_widget(qapp)
TIMERS[0]()  # warm-up tick
for n in (1, 2):
    qapp.actual_calls.clear()
    TIMERS[0]()
    by_method = collections.Counter(c[1] for c in qapp.actual_calls)
    print(f"3. tick {n}: {len(qapp.actual_calls)} calls", dict(sorted(by_method.items())))
