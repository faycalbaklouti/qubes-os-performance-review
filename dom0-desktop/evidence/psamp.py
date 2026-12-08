#!/usr/bin/env python3
# Read-only per-process sampler: CPU ns (schedstat), context switches, per-second activity.
# usage: python3 - SECONDS PATTERN1,PATTERN2,...   (patterns match /proc/<pid>/cmdline substrings)
import os, sys, time
dur = float(sys.argv[1]); pats = sys.argv[2].split(',')
def cmd(p):
    try:
        with open(f'/proc/{p}/cmdline','rb') as f: return f.read().replace(b'\0',b' ').decode(errors='replace').strip()
    except OSError: return ''
pids = {}
for p in os.listdir('/proc'):
    if p.isdigit():
        c = cmd(p)
        for pat in pats:
            if pat and pat in c and 'psamp' not in c and 'python3 -' not in c:
                pids[p] = (pat, c[:90]); break
def snap(p):
    run = 0; sw = 0
    try:
        for t in os.listdir(f'/proc/{p}/task'):
            with open(f'/proc/{p}/task/{t}/schedstat') as f: run += int(f.read().split()[0])
            with open(f'/proc/{p}/task/{t}/status') as f:
                for l in f:
                    if 'ctxt_switches' in l: sw += int(l.split()[1])
    except OSError: pass
    return run, sw
t0 = time.monotonic(); first = {p: snap(p) for p in pids}; prev = dict(first)
series = {p: [] for p in pids}
n = int(dur)
for i in range(n):
    time.sleep(max(0, t0 + i + 1 - time.monotonic()))
    for p in pids:
        s = snap(p); d = (s[0]-prev[p][0], s[1]-prev[p][1]); prev[p] = s
        series[p].append(d)
el = time.monotonic() - t0
print(f'# elapsed={el:.1f}s')
print('# pid       cpu_ms  cpu%   wakeups/s  active_secs  max_ms_in_1s  name')
for p,(pat,c) in sorted(pids.items(), key=lambda kv: -(prev[kv[0]][0]-first[kv[0]][0])):
    cpu = (prev[p][0]-first[p][0])/1e6; sw = prev[p][1]-first[p][1]
    act = sum(1 for d in series[p] if d[1] > 0)
    mx = max((d[0] for d in series[p]), default=0)/1e6
    print(f'{p:>8} {cpu:9.1f} {cpu/el/10:6.3f} {sw/el:9.2f} {act:8d} {mx:12.1f}  {c}')
    # periodic spikes: seconds with >5 ms cpu
    spikes = [(i, round(d[0]/1e6,1), d[1]) for i,d in enumerate(series[p]) if d[0] > 5e6]
    if spikes: print('     spikes(sec,ms,sw):', spikes[:40])
