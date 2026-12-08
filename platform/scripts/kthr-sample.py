#!/usr/bin/python3
# Read-only sampler (only reads /proc): per-thread voluntary/involuntary context
# switches, CPU time, plus /proc/interrupts, /proc/softirqs and /proc/stat deltas.
# usage: python3 kthr-sample.py SECONDS [thread-name-regex] [topN]
import os, sys, time, re
interval = float(sys.argv[1]) if len(sys.argv) > 1 else 30.0
pat = re.compile(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
topn = int(sys.argv[3]) if len(sys.argv) > 3 else 60


def threads():
    out = {}
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            tids = os.listdir('/proc/%s/task' % pid)
        except OSError:
            continue
        for tid in tids:
            base = '/proc/%s/task/%s' % (pid, tid)
            try:
                with open(base + '/status') as f:
                    st = f.read()
                with open(base + '/stat') as f:
                    stat = f.read()
            except OSError:
                continue
            name = st.split('\n', 1)[0].split('\t', 1)[1]
            if pat and not pat.search(name):
                continue
            v = int(re.search(r'voluntary_ctxt_switches:\s+(\d+)', st).group(1))
            nv = int(re.search(r'nonvoluntary_ctxt_switches:\s+(\d+)', st).group(1))
            rest = stat.rsplit(')', 1)[1].split()
            out[tid] = (name, v, nv, int(rest[11]) + int(rest[12]), int(rest[36]))
    return out


def irqs():
    res = {}
    with open('/proc/interrupts') as f:
        ncpu = len(f.readline().split())
        for line in f:
            parts = line.split()
            if not parts:
                continue
            key = parts[0].rstrip(':')
            counts = []
            for p in parts[1:1 + ncpu]:
                if p.isdigit():
                    counts.append(int(p))
                else:
                    break
            desc = ' '.join(parts[1 + len(counts):])
            res[key] = (counts, desc)
    return res


def softirqs():
    res = {}
    with open('/proc/softirqs') as f:
        f.readline()
        for line in f:
            parts = line.split()
            res[parts[0].rstrip(':')] = [int(x) for x in parts[1:]]
    return res


def stat():
    res = {}
    with open('/proc/stat') as f:
        for line in f:
            p = line.split()
            if p[0] in ('ctxt', 'processes'):
                res[p[0]] = int(p[1])
    return res


t_a, i_a, s_a, st_a = threads(), irqs(), softirqs(), stat()
t0 = time.time()
time.sleep(interval)
t_b, i_b, s_b, st_b = threads(), irqs(), softirqs(), stat()
dt = time.time() - t0
hz = os.sysconf('SC_CLK_TCK')

rows = []
for tid, (name, v, nv, t, cpu) in t_b.items():
    if tid not in t_a:
        continue
    _, v0, nv0, t0_, _ = t_a[tid]
    rows.append(((v - v0) / dt, (nv - nv0) / dt, (t - t0_) / hz / dt * 100, tid, cpu, name))
rows.sort(reverse=True)
print('# interval=%.1fs threads=%d sum_voluntary_switches/s=%.1f ctxt/s=%.1f forks/s=%.2f' % (
    dt, len(rows), sum(r[0] for r in rows),
    (st_b['ctxt'] - st_a['ctxt']) / dt, (st_b['processes'] - st_a['processes']) / dt))
print('# vol/s  invol/s  cpu%   tid  lastcpu  name')
for r in rows[:topn]:
    print('%8.2f %6.2f %6.3f %8s cpu%-3d %s' % r)

print('# interrupts/s (total, per-cpu) for sources > 1/s')
for key, (cb, desc) in i_b.items():
    if key not in i_a:
        continue
    ca = i_a[key][0]
    d = [(x - y) / dt for x, y in zip(cb, ca)]
    if sum(d) > 1:
        print('%-6s %8.1f  [%s]  %s' % (key, sum(d), ' '.join('%.0f' % x for x in d), desc[:60]))
print('# softirqs/s (total, per-cpu)')
for key, cb in s_b.items():
    d = [(x - y) / dt for x, y in zip(cb, s_a[key])]
    if sum(d) > 0.5:
        print('%-8s %8.1f  [%s]' % (key, sum(d), ' '.join('%.0f' % x for x in d)))
