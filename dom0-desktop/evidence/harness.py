#!/usr/bin/env python3
# Live, read-only startup harness: runs the INSTALLED widget init code against the live
# qubesd, with tray icons / notifications / subprocesses stubbed so nothing is shown or
# started, and counts every Admin API call (method) and its wall time.
# usage (as session user, DISPLAY set): python3 - WIDGET [loop_seconds]
import os, sys, time, collections, asyncio
T0 = time.perf_counter()
W = sys.argv[1]; LOOP = float(sys.argv[2]) if len(sys.argv) > 2 else 4.0
import qubesadmin, qubesadmin.app, qubesadmin.events
counts = collections.Counter(); phase = ['import']; per_phase = collections.defaultdict(collections.Counter)
tcall = collections.Counter()
_orig = qubesadmin.app.QubesLocal.qubesd_call
def _counting(self, dest, method, *a, **k):
    t = time.perf_counter()
    try:
        return _orig(self, dest, method, *a, **k)
    finally:
        dt = time.perf_counter() - t
        key = method + ("+" + str(a[0]) if os.environ.get("HARG") and a and a[0] else ""); counts[key] += 1; per_phase[phase[0]][key] += 1; tcall[phase[0]] += dt
qubesadmin.app.QubesLocal.qubesd_call = _counting
_orig_rs = qubesadmin.app.QubesLocal.run_service
def _rs(self, *a, **k):
    per_phase[phase[0]]['QREXEC:' + str(a[1] if len(a) > 1 else k.get('service'))] += 1
    raise RuntimeError('run_service stubbed by harness')
qubesadmin.app.QubesLocal.run_service = _rs
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio, GLib
class _Dummy:
    def __init__(self, *a, **k): pass
    def __getattr__(self, n): return lambda *a, **k: None
Gtk.StatusIcon = _Dummy
Gtk.main = lambda *a, **k: None
_set_id = Gio.Application.set_application_id
Gio.Application.set_application_id = lambda self, i: _set_id(self, 'org.qubes.pbdesk.h%d' % os.getpid())
Gio.Application.send_notification = lambda *a, **k: None
async def _noexec(*a, **k):
    per_phase[phase[0]]['EXEC:' + os.path.basename(str(a[0]))] += 1
    raise RuntimeError('exec stubbed by harness')
asyncio.create_subprocess_exec = _noexec
T_imp0 = time.perf_counter()
qapp = qubesadmin.Qubes()
def run_loop(disps, secs):
    loop = asyncio.get_event_loop()
    tasks = [asyncio.ensure_future(d.listen_for_events()) for d in disps]
    try:
        loop.run_until_complete(asyncio.wait(tasks, timeout=secs))
    finally:
        for t in tasks: t.cancel()
marks = {}
if W == 'qui-domains':
    import qui.tray.domains as m
    disp = qubesadmin.events.EventsDispatcher(qapp)
    sdisp = qubesadmin.events.EventsDispatcher(qapp, api_method='admin.vm.Stats')
    phase[0] = 'init'; t = time.perf_counter()
    app = m.DomainTray('x', qapp, disp, sdisp); app.run(); marks['init_s'] = time.perf_counter() - t
    orig_ra = app.refresh_all
    def ra(*a, **k):
        phase[0] = 'connection-established'; t = time.perf_counter(); orig_ra(*a, **k)
        marks['refresh_all_s'] = time.perf_counter() - t; phase[0] = 'events-after'
    disp.remove_handler('connection-established', app.refresh_all)
    disp.add_handler('connection-established', ra)
    run_loop([disp, sdisp], LOOP)
    phase[0] = 'refresh_tooltips'; t = time.perf_counter(); app.refresh_tooltips(); marks['refresh_tooltips_s'] = time.perf_counter() - t
    phase[0] = 'have_running_and_all_are_paused'; t = time.perf_counter(); app.have_running_and_all_are_paused(); marks['pause_check_s'] = time.perf_counter() - t
elif W == 'qui-devices':
    import qui.devices.device_widget as m
    disp = qubesadmin.events.EventsDispatcher(qapp)
    phase[0] = 'init'; t = time.perf_counter()
    app = m.DevicesTray('x', qapp, disp); marks['init_s'] = time.perf_counter() - t
    phase[0] = 'events-after'; run_loop([disp], LOOP)
elif W == 'qui-updates':
    import qui.tray.updates as m
    disp = qubesadmin.events.EventsDispatcher(qapp)
    phase[0] = 'init'; t = time.perf_counter()
    app = m.UpdatesTray('x', qapp, disp); app.run(); marks['init_s'] = time.perf_counter() - t
    phase[0] = 'events-after'; run_loop([disp], LOOP)
elif W == 'qui-disk-space':
    import qui.tray.disk_space as m
    phase[0] = 'init'; t = time.perf_counter()
    app = m.DiskSpace(); marks['init_s'] = time.perf_counter() - t
    phase[0] = 'refresh_icon_2nd'; t = time.perf_counter(); app.refresh_icon(); marks['refresh_icon_s'] = time.perf_counter() - t
elif W == 'qubes-app-menu':
    import qubes_menu.appmenu as m
    disp = qubesadmin.events.EventsDispatcher(qapp)
    phase[0] = 'init'; t = time.perf_counter()
    app = m.AppMenu(qapp, disp); app.start_in_background = True
    app.perform_setup(); app.primary = True; app.initialize_state(); marks['init_s'] = time.perf_counter() - t
    phase[0] = 'events-after'; run_loop([disp], LOOP)
elif W == 'qvm-start-daemon':
    import qubesadmin.tools.qvm_start_daemon as m
    m.get_monitor_layout = lambda: ['1920 1080 0 0\n']
    phase[0] = 'init'; t = time.perf_counter()
    launcher = m.DAEMONLauncher(app=qapp, enabled_services=['guivm', 'audiovm'])
    disp = qubesadmin.events.EventsDispatcher(qapp)  # enables the client cache like the real daemon
    list(qapp.domains); qapp._invalidate_cache_all()  # state right after 'connection-established'
    phase[0] = 'connection-established'
    launcher.on_connection_established(None, None)
    loop = asyncio.get_event_loop(); loop.run_until_complete(asyncio.sleep(2))
    marks['conn_est_s'] = time.perf_counter() - t
print(f'# widget={W} python_import_s={T_imp0 - T0:.2f} marks=' + ' '.join(f'{k}={v:.3f}' for k, v in marks.items()))
for ph, c in per_phase.items():
    print(f'## phase {ph}: {sum(c.values())} calls, {tcall[ph]:.3f}s in qubesd_call')
    for meth, n in c.most_common(): print(f'   {n:5d} {meth}')
