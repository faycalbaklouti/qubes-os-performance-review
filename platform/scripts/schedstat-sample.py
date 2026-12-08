#!/usr/bin/python3
# Read-only: on-CPU time (ns, /proc/PID/schedstat field 1) and slices of
# threads matching REGEX over an interval.  usage: schedstat-sample.py REGEX SECONDS
import os, re, sys, time
pat = re.compile(sys.argv[1]); dur = float(sys.argv[2])
def snap():
    r = {}
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            name = open('/proc/%s/comm' % p).read().strip()
            if not pat.search(name):
                continue
            run, wait, slices = map(int, open('/proc/%s/schedstat' % p).read().split())
            st = open('/proc/%s/status' % p).read()
            vol = int(re.search(r'\nvoluntary_ctxt_switches:\s+(\d+)', st).group(1))
            r[p] = (name, run, wait, slices, vol)
        except (OSError, ValueError):
            pass
    return r
a = snap(); t0 = time.time(); time.sleep(dur); b = snap(); dt = time.time() - t0
n = 0; run = wait = sl = vol = 0
for p, (name, r1, w1, s1, v1) in b.items():
    if p in a:
        n += 1; run += r1 - a[p][1]; wait += w1 - a[p][2]; sl += s1 - a[p][3]; vol += v1 - a[p][4]
print('threads=%d interval=%.1fs wakeups/s=%.1f oncpu_us/s=%.1f oncpu_us_per_wakeup=%.2f rq_wait_us_per_wakeup=%.2f' % (
    n, dt, vol / dt, run / 1e3 / dt, run / 1e3 / max(vol, 1), wait / 1e3 / max(vol, 1)))
