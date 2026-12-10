#!/usr/bin/python3
# usage: d0proc.py SECONDS NAME=PID ...   CPU time and context switches of dom0 processes over SECONDS
import os
import sys
import time

dur = float(sys.argv[1])
procs = [a.split('=', 1) for a in sys.argv[2:]]
tck = os.sysconf('SC_CLK_TCK')


def sample(pid):
    try:
        f = open('/proc/%s/stat' % pid).read().rsplit(')', 1)[1].split()
        cs = 0
        for t in os.listdir('/proc/%s/task' % pid):
            for line in open('/proc/%s/task/%s/status' % (pid, t)):
                if 'ctxt_switches' in line:
                    cs += int(line.split(':')[1])
        return int(f[11]), int(f[12]), cs
    except (OSError, IndexError, ValueError):
        return None


before = {n: sample(p) for n, p in procs if p}
t0 = time.time()
time.sleep(dur)
after = {n: sample(p) for n, p in procs if p}
dt = time.time() - t0
parts = []
for name, pid in procs:
    a, b = before.get(name), after.get(name)
    if a is None or b is None:
        parts.append('%s missing' % name)
        continue
    parts.append('%s usr=%.2f%% sys=%.2f%% cs/s=%.0f' % (
        name, 100.0 * (b[0] - a[0]) / tck / dt, 100.0 * (b[1] - a[1]) / tck / dt, (b[2] - a[2]) / dt))
print('DOM0 dt=%.1fs %s' % (dt, ' | '.join(parts)), flush=True)
