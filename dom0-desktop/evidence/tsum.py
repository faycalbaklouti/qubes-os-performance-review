#!/usr/bin/env python3
# Summarize pbdesk ftrace instance: Admin API calls per process/method, execs.
# usage: python3 - [t_start t_end] < trace   (times = trace timestamps; optional)
import sys, re, collections
t0 = float(sys.argv[1]) if len(sys.argv) > 2 else 0.0
t1 = float(sys.argv[2]) if len(sys.argv) > 2 else 1e18
pat = re.compile(r'^\s*(.+?)-(\d+)\s+\[\d+\]\s+\S+\s+([\d.]+): (\w+): (.*)$')
calls = collections.Counter(); bycomm = collections.Counter(); methods = collections.Counter()
execs = collections.Counter(); lvm = []
for line in sys.stdin:
    m = pat.match(line)
    if not m: continue
    comm, tid, ts, ev, rest = m.groups(); ts = float(ts)
    if not (t0 <= ts <= t1): continue
    if ev == 'pbdesk_sendto':
        b = re.search(r'buf="([^"]*)"', rest).group(1)
        meth = b.split('+', 1)[0]; dest = b.rsplit(' ', 1)[-1]
        arg = b.split('+', 1)[1].split(' ', 1)[0] if '+' in b else ''
        bycomm[comm] += 1; methods[(comm, meth)] += 1
    elif ev == 'sched_process_exec':
        fn = re.search(r'filename=(\S+)', rest).group(1)
        execs[fn] += 1
        if 'lvm' in fn or fn.endswith('/lvs'): lvm.append(round(ts, 2))
print('# Admin API calls per process'); [print(f'{n:6d}  {c}') for c, n in bycomm.most_common()]
print('# per process+method'); [print(f'{n:6d}  {c:18s} {mm}') for (c, mm), n in methods.most_common(60)]
print('# lvm execs:', len(lvm), lvm[:40])
print('# top execs'); [print(f'{n:5d} {f}') for f, n in execs.most_common(25)]
