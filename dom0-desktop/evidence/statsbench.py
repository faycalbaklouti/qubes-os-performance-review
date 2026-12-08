#!/usr/bin/env python3
# Microbenchmark (lab): cost of qui-domains' vm-stats handler while its menu is hidden,
# using the INSTALLED widget code (no tray icon shown, no API calls in the handler).
import time, asyncio, os
import gi; gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio
class _D:
    def __init__(self, *a, **k): pass
    def __getattr__(self, n): return lambda *a, **k: None
Gtk.StatusIcon = _D
_s = Gio.Application.set_application_id
Gio.Application.set_application_id = lambda self, i: _s(self, 'org.qubes.pbdesk.s%d' % os.getpid())
import qubesadmin, qubesadmin.events
import qui.tray.domains as m
qapp = qubesadmin.Qubes(); d = qubesadmin.events.EventsDispatcher(qapp)
sd = qubesadmin.events.EventsDispatcher(qapp, api_method='admin.vm.Stats')
app = m.DomainTray('x', qapp, d, sd); app.run()
vms = [vm for vm in app.menu_items if vm.klass != 'AdminVM' and vm.is_running()]
N = 200
t = time.process_time(); w = time.perf_counter()
for i in range(N):
    for vm in vms:
        sd.handle(vm.name, 'vm-stats', memory_kb=str(400000 + i), cpu_usage=str(i % 3))
cpu = time.process_time() - t
print(f'running_vms={len(vms)} ticks={N} cpu_per_tick_ms={cpu/N*1000:.3f} cpu_per_vm_event_us={cpu/N/len(vms)*1e6:.1f}')
# a 'zero' cpu_usage takes the style-context path (INSENSITIVE colour lookup) on every tick
t = time.process_time()
for i in range(N):
    for vm in vms: sd.handle(vm.name, 'vm-stats', memory_kb='400000', cpu_usage='0')
print(f'cpu_usage=0 path: cpu_per_vm_event_us={(time.process_time()-t)/N/len(vms)*1e6:.1f}')
# irrelevant event to a dispatcher without matching handler (what qui-clipboard does for most events)
d2 = qubesadmin.events.EventsDispatcher(qapp); d2.add_handler('domain-feature-set:foo', lambda *a, **k: None)
t = time.process_time()
for i in range(2000): d2.handle(vms[0].name, 'property-reset:xid', name='xid')
print(f'unhandled event dispatch: {(time.process_time()-t)/2000*1e6:.1f} us/event (excl. socket read/parse)')
