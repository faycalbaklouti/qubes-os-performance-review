import os, sys, time, collections
T = float(sys.argv[1]) if len(sys.argv) > 1 else 30
HZ = os.sysconf('SC_CLK_TCK')
def stat(pid):
    s = open('/proc/%s/stat' % pid).read()
    comm = s[s.index('(')+1:s.rindex(')')]
    f = s[s.rindex(')')+2:].split()
    # f[0]=state f[1]=ppid ; utime=f[11] stime=f[12] cutime=f[13] cstime=f[14]
    return comm, int(f[1]), int(f[11]) + int(f[12]), int(f[13]) + int(f[14])
def snap():
    r = {}
    for p in os.listdir('/proc'):
        if p.isdigit():
            try: r[int(p)] = stat(p)
            except Exception: pass
    return r
def cpu_total():
    f = open('/proc/stat').readline().split()[1:]
    v = list(map(int, f)); return sum(v), v[3] + v[4]
me = os.getpid()
s0 = snap(); c0 = cpu_total(); t0 = time.time()
seen = set(s0)
new = collections.Counter(); parents = collections.Counter(); cmds = {}
while time.time() - t0 < T:
    for p in os.listdir('/proc'):
        if not p.isdigit(): continue
        pid = int(p)
        if pid in seen: continue
        seen.add(pid)
        try:
            comm, ppid, _, _ = stat(pid)
            pcomm = stat(ppid)[0] if ppid > 1 else 'init'
            cl = open('/proc/%d/cmdline' % pid, 'rb').read().replace(b'\0', b' ').decode(errors='replace')[:110]
        except Exception:
            continue
        if ppid == me: continue
        key = (comm, pcomm)
        new[key] += 1
        cmds.setdefault(key, cl)
    time.sleep(0.02)
dt = time.time() - t0
s1 = snap(); c1 = cpu_total()
tot = c1[0] - c0[0]; idle = c1[1] - c0[1]
print("interval %.1fs  busy %.2f%% of all CPUs (jiffies busy %d / total %d)" % (dt, 100.0 * (tot - idle) / tot, tot - idle, tot))
print("new processes seen (comm <- parent comm): count, per-minute, example cmdline")
for k, v in new.most_common(25):
    print("%5d %6.1f/min  %-22s <- %-18s %s" % (v, v * 60 / dt, k[0][:22], k[1][:18], cmds[k]))
print("long-lived: delta own CPU jiffies, delta reaped-children CPU jiffies (HZ=%d)" % HZ)
rows = []
for pid, v in s1.items():
    if pid in s0 and s0[pid][0] == v[0]:
        rows.append((v[3] - s0[pid][3], v[2] - s0[pid][2], pid, v[0]))
rows.sort(reverse=True)
for r in rows[:12]:
    print("  children %5d  own %5d  pid %7d %s" % r)
