#!/usr/bin/python3
# Read-only: per-step voluntary context switches (= wakeups of a sleeping
# kernel thread) of threads whose name matches REGEX, plus totals.
# usage: python3 thr-series.py REGEX DURATION_S STEP_S
import os, re, sys, time

pat = re.compile(sys.argv[1])
duration = float(sys.argv[2])
step = float(sys.argv[3])


def snap():
    res = {}
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            with open('/proc/%s/status' % pid) as f:
                st = f.read()
        except OSError:
            continue
        name = st.split('\n', 1)[0].split('\t', 1)[1]
        if not pat.search(name):
            continue
        v = int(re.search(r'\nvoluntary_ctxt_switches:\s+(\d+)', st).group(1))
        res[pid] = (name, v)
    return res


def irq_line(key):
    with open('/proc/interrupts') as f:
        for line in f:
            p = line.split()
            if p and p[0].rstrip(':') == key:
                return sum(int(x) for x in p[1:] if x.isdigit())
    return 0


start = snap()
names = sorted(set(n for n, _ in start.values()))
print('# threads: %s' % ' '.join('%s=%s' % (n, p) for p, (n, _) in sorted(start.items(), key=lambda x: x[1][0])))
prev = start
t0 = time.time()
tot = {}
cal0, loc0 = irq_line('CAL'), irq_line('LOC')
while time.time() - t0 < duration:
    time.sleep(step)
    cur = snap()
    row = []
    for p, (n, v) in sorted(cur.items(), key=lambda x: x[1][0]):
        d = v - prev.get(p, (n, v))[1]
        tot[n] = tot.get(n, 0) + d
        row.append('%d' % d)
    print('t=%6.1f %s' % (time.time() - t0, ' '.join(row)))
    prev = cur
dt = time.time() - t0
print('# per-thread wakeups/s over %.1fs: %s' % (dt, ' '.join('%s=%.2f' % (n, c / dt) for n, c in sorted(tot.items()))))
print('# total wakeups/s: %.2f' % (sum(tot.values()) / dt))
