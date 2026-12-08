#!/usr/bin/python3
# pb-dom0mgmt: count Admin API calls of one qui-disk-space refresh (read-only; client-side monkeypatch)
import collections, time, sys
import qubesadmin, qubesadmin.app

calls = collections.Counter()
ctime = collections.Counter()
orig = qubesadmin.app.QubesLocal.qubesd_call


def counted(self, dest, method, arg=None, payload=None, payload_stream=None):
    t0 = time.perf_counter()
    try:
        return orig(self, dest, method, arg, payload, payload_stream)
    finally:
        calls[method] += 1
        ctime[method] += time.perf_counter() - t0


qubesadmin.app.QubesLocal.qubesd_call = counted
import qui.tray.disk_space as ds  # noqa

qapp = qubesadmin.Qubes()
for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 1):
    calls.clear(); ctime.clear()
    t0 = time.perf_counter()
    if len(sys.argv) > 2 and sys.argv[2] == 'cached':
        # proposed: one admin.vm.List snapshot (with power states) per refresh
        qapp.cache_enabled = True
        qapp.domains.refresh_cache(force=True)
    p = ds.PoolUsageData(qapp)
    v = ds.VMUsageData(qapp)
    if len(sys.argv) > 2 and sys.argv[2] == 'cached':
        qapp.cache_enabled = False
    el = time.perf_counter() - t0
    print('refresh #%d: wall=%.3fs calls=%d time_in_calls=%.3fs' % (i, el, sum(calls.values()), sum(ctime.values())))
    for m, c in calls.most_common(10):
        print('  %-32s %4d calls %7.1f ms total %6.2f ms/call' % (m, c, ctime[m] * 1000, ctime[m] * 1000 / c))
