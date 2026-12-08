#!/usr/bin/env python3
# Live A/B for proposal B2: after 'connection-established' clears the client cache, take each
# qube's power state from the admin.vm.List reply instead of one admin.vm.CurrentState per qube.
import collections, time
import qubesadmin, qubesadmin.app, qubesadmin.events
calls = collections.Counter()
_o = qubesadmin.app.QubesLocal.qubesd_call
def _c(self, dest, method, *a, **k):
    calls[method] += 1
    return _o(self, dest, method, *a, **k)
qubesadmin.app.QubesLocal.qubesd_call = _c
def run(patched):
    calls.clear()
    app = qubesadmin.Qubes(); qubesadmin.events.EventsDispatcher(app)   # cache on, as in widgets
    list(app.domains)                      # objects exist (widget already initialised)
    app._invalidate_cache_all()            # what 'connection-established' does
    calls.clear(); t = time.perf_counter()
    states = {vm.name: vm.get_power_state() for vm in app.domains}   # refresh_all / qvm-start-daemon pattern
    dt = time.perf_counter() - t; n = dict(calls)
    # correctness: compare with a direct CurrentState for every qube
    bad = [name for name, st in states.items()
           if app.domains[name]._get_current_state()['power_state'] != st]
    return n, dt, len(states), bad
VMC = qubesadmin.app.VMCollection
orig_rc = VMC.refresh_cache
def patched_rc(self, force=False):
    listed = force or self._vm_list is None
    orig_rc(self, force)
    if listed and self.app.cache_enabled:
        for name, vm in self._vm_objects.items():
            state = self._vm_list.get(name, {}).get('state')
            if state is not None:
                vm._power_state_cache = state
a = run(False)
VMC.refresh_cache = patched_rc
b = run(True)
print('A installed : calls=%s time=%.3fs qubes=%d mismatches=%s' % a)
print('B patched   : calls=%s time=%.3fs qubes=%d mismatches=%s' % b)
