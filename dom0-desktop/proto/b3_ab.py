#!/usr/bin/env python3
# Live A/B for proposal B3 (qui-devices): skip Available/Attached for qubes that are not running.
# Runs the INSTALLED DevicesTray init twice (original, patched) headless and compares the
# resulting device / attachment / assignment state.
import os, time, collections
import qubesadmin, qubesadmin.app, qubesadmin.events, qubesadmin.exc
calls = collections.Counter()
_o = qubesadmin.app.QubesLocal.qubesd_call
def _c(self, dest, method, *a, **k):
    calls[method] += 1
    return _o(self, dest, method, *a, **k)
qubesadmin.app.QubesLocal.qubesd_call = _c
import gi; gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio
class _D:
    def __init__(self, *a, **k): pass
    def __getattr__(self, n): return lambda *a, **k: None
Gtk.StatusIcon = _D
_s = Gio.Application.set_application_id; _n = [0]
def _setid(self, i):
    _n[0] += 1; _s(self, 'org.qubes.pbdesk.b3x%d.n%d' % (os.getpid(), _n[0]))
Gio.Application.set_application_id = _setid
import qui.devices.device_widget as m
from qui.devices import backend
orig_init = m.DevicesTray.initialize_dev_data
def running(vm):
    try: return vm.is_running()
    except qubesadmin.exc.QubesException: return True
def patched_init(self):
    for domain in self.qapp.domains:
        if not running(domain): continue
        for devclass in m.DEV_TYPES:
            try:
                for device in domain.devices[devclass]:
                    self.devices[backend.Device.id_from_device(device)] = backend.Device(device, self)
            except qubesadmin.exc.QubesException:
                continue
    for device in self.devices.values():
        if device.parent:
            for p in self.devices.values():
                if p.port == device.parent: p.has_children = True
    for domain in self.qapp.domains:
        r = running(domain)
        for devclass in m.DEV_TYPES:
            try:
                for device in (domain.devices[devclass].get_attached_devices() if r else ()):
                    dev = backend.Device.id_from_device(device)
                    if dev in self.devices: self.devices[dev].attachments.add(backend.VM(domain))
                for device in domain.devices[devclass].get_assigned_devices():
                    dev = backend.Device.id_from_device(device)
                    if dev in self.devices: self.devices[dev].assignments.add(backend.VM(domain))
            except qubesadmin.exc.QubesException:
                continue
    for device in self.devices.values():
        if device.device_class == 'webcam' and device.parent: self.cameras_to_hide.append(device.parent)
def snapshot(t):
    return {k: (sorted(map(str, d.attachments)), sorted(map(str, d.assignments)), d.has_children) for k, d in t.devices.items()}
res = {}
for label, fn in (('A installed', orig_init), ('B patched', patched_init)):
    m.DevicesTray.initialize_dev_data = fn
    qapp = qubesadmin.Qubes(); d = qubesadmin.events.EventsDispatcher(qapp)
    calls.clear(); t = time.perf_counter()
    tray = m.DevicesTray('x', qapp, d)
    res[label] = (dict(calls), time.perf_counter() - t, snapshot(tray), sorted(map(str, tray.vms)))
for k, (c, dt, snap, vms) in res.items():
    print('%s: %d calls %.2fs devices=%d attached=%d assigned=%d' % (k, sum(c.values()), dt, len(snap),
          sum(len(v[0]) for v in snap.values()), sum(len(v[1]) for v in snap.values())))
print('identical device/attachment/assignment state:', res['A installed'][2] == res['B patched'][2],
      '| identical attachable-qube list:', res['A installed'][3] == res['B patched'][3])
