#!/usr/bin/python3
# pb-dom0mgmt: count Admin API calls made by a qubesadmin tool (client-side monkeypatch only).
# usage: apicount.py <module> [args...]   e.g. apicount.py qvm_ls --raw-data
import collections, importlib, io, sys, time, contextlib
import qubesadmin.app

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
mod = importlib.import_module('qubesadmin.tools.' + sys.argv[1])
t0 = time.perf_counter()
out = io.StringIO()
with contextlib.redirect_stdout(out):
    try:
        rc = mod.main(sys.argv[2:])
    except SystemExit as e:
        rc = e.code
el = time.perf_counter() - t0
print('tool=%s args=%s rc=%s wall=%.3fs total_calls=%d time_in_calls=%.3fs out_lines=%d' % (
    sys.argv[1], ' '.join(sys.argv[2:]), rc, el, sum(calls.values()), sum(ctime.values()),
    out.getvalue().count('\n')))
for m, c in calls.most_common(12):
    print('  %-40s %5d calls  %.1f ms total  %.2f ms/call' % (m, c, ctime[m] * 1000, ctime[m] * 1000 / c))
