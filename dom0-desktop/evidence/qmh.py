#!/usr/bin/env python3
# Live read-only harness for the INSTALLED Qube Manager data model (no Qt window):
# counts Admin API calls for loading all VmInfo rows and for one power-event update.
import sys, time, collections, os
import qubesadmin, qubesadmin.app, qubesadmin.events
per = collections.defaultdict(collections.Counter); ph = ['import']; tt = collections.Counter()
_o = qubesadmin.app.QubesLocal.qubesd_call
def _c(self, dest, method, *a, **k):
    t = time.perf_counter()
    try: return _o(self, dest, method, *a, **k)
    finally: per[ph[0]][method] += 1; tt[ph[0]] += time.perf_counter() - t
qubesadmin.app.QubesLocal.qubesd_call = _c
from qubesmanager import qube_manager as qm
qapp = qubesadmin.Qubes(); disp = qubesadmin.events.EventsDispatcher(qapp)
ph[0] = 'load all rows (QubesCache.add_vm for every qube)'; t = time.perf_counter()
cache = qm.QubesCache(qapp)
for vm in qapp.domains: cache.add_vm(vm)
t_load = time.perf_counter() - t
running = [i for i in cache if i.vm.klass not in ('AdminVM',) and i.vm.is_running()]
ph[0] = 'one power event on a running AppVM (update size_on_disk=True)'; t = time.perf_counter()
running[0].update(update_size_on_disk=True, event='domain-start'); t_ev = time.perf_counter() - t
ph[0] = 'update_running_size timer tick (every 60 s focused / 300 s background)'; t = time.perf_counter()
for vm in qapp.domains:
    if vm.is_running(): cache.get_vm(qid=vm.qid).update(update_size_on_disk=True, event='disk_size')
t_tick = time.perf_counter() - t
print(f'# qubes={len(cache)} running(non-dom0)={len(running)} load_s={t_load:.2f} event_s={t_ev:.3f} tick_s={t_tick:.3f} (event VM={running[0].name})')
for p, c in per.items():
    print(f'## {p}: {sum(c.values())} calls, {tt[p]:.3f}s in qubesd_call')
    for m, n in c.most_common(): print(f'   {n:5d} {m}')
