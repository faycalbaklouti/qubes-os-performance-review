import os, sys, time, json, subprocess, collections
# usage: python3 - WARMUP SECONDS
W = float(sys.argv[1]) if len(sys.argv) > 1 else 20
T = float(sys.argv[2]) if len(sys.argv) > 2 else 120
HZ = os.sysconf('SC_CLK_TCK')
time.sleep(W)


def stat(pid):
    s = open('/proc/%s/stat' % pid).read()
    comm = s[s.index('(') + 1:s.rindex(')')]
    f = s[s.rindex(')') + 2:].split()
    return comm, int(f[1]), int(f[11]) + int(f[12]), int(f[13]) + int(f[14])


def snap():
    r = {}
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                r[int(p)] = stat(p)
            except Exception:
                pass
    return r


def cpu_total():
    v = list(map(int, open('/proc/stat').readline().split()[1:]))
    return sum(v), v[3] + v[4], v


def forks():
    for l in open('/proc/stat'):
        if l.startswith('processes'):
            return int(l.split()[1])


def ds():
    r = {}
    for l in open('/proc/diskstats'):
        f = l.split()
        if f[2] in ('xvda', 'xvdb'):
            r[f[2]] = (int(f[7]), int(f[9]))
    return r


def wbytes(pid):
    try:
        for l in open('/proc/%d/io' % pid):
            if l.startswith('write_bytes:'):
                return int(l.split()[1])
    except Exception:
        return 0
    return 0


def size(p):
    try:
        return os.stat(p).st_size
    except Exception:
        return 0


jpid = int(subprocess.run(['pidof', 'systemd-journald'], capture_output=True, text=True).stdout.split()[0])
me = os.getpid()
t0r = time.time()
s0 = snap(); c0 = cpu_total(); f0 = forks(); d0 = ds(); j0 = wbytes(jpid); l0 = size('/run/tor/log')
t0 = time.time()
seen = set(s0)
new = collections.Counter(); cmds = {}
while time.time() - t0 < T:
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        pid = int(p)
        if pid in seen:
            continue
        seen.add(pid)
        try:
            comm, ppid, _, _ = stat(pid)
            if ppid == me:
                continue
            pcomm = stat(ppid)[0] if ppid > 1 else 'init'
            cl = open('/proc/%d/cmdline' % pid, 'rb').read().replace(b'\0', b' ').decode(errors='replace')[:100]
        except Exception:
            continue
        key = (comm, pcomm)
        new[key] += 1
        cmds.setdefault(key, cl)
    time.sleep(0.02)
dt = time.time() - t0
s1 = snap(); c1 = cpu_total(); f1 = forks(); d1 = ds(); j1 = wbytes(jpid); l1 = size('/run/tor/log')
t1r = time.time()
tot = c1[0] - c0[0]; idle = c1[1] - c0[1]
names = ['user', 'nice', 'system', 'idle', 'iowait', 'irq', 'softirq', 'steal']
split = ' '.join('%s=%.1f%%' % (n, 100.0 * (c1[2][k] - c0[2][k]) / tot) for k, n in enumerate(names))
print('# host=%s window=%.0fs ncpu=%d' % (os.uname().nodename, dt, os.cpu_count()))
print('# busy %.2f%% of all vCPUs (%s)' % (100.0 * (tot - idle) / tot, split))
print('# forks/s %.2f' % ((f1 - f0) / dt))
for k in d1:
    print('# disk %s: writes/s %.2f  KiB/s %.1f' % (k, (d1[k][0] - d0[k][0]) / dt, (d1[k][1] - d0[k][1]) * 512 / 1024 / dt))
print('# journald write_bytes KiB/s %.1f ; /run/tor/log growth B/s %.1f (size %d)' % ((j1 - j0) / 1024 / dt, (l1 - l0) / dt, l1))
print('# own measurement CPU s: %.2f' % ((stat(me)[2] - s0[me][2]) / HZ if me in s0 else 0))
rows = []
for pid, v in s1.items():
    if pid in s0 and s0[pid][0] == v[0]:
        rows.append((v[3] - s0[pid][3], v[2] - s0[pid][2], pid, v[0]))
rows.sort(reverse=True)
print('# top long-lived: reaped-children CPU %%1cpu, own CPU %%1cpu, pid, comm')
for r in rows[:10]:
    if r[0] + r[1] == 0:
        break
    print('   %6.2f %6.2f %7d %s' % (100.0 * r[0] / HZ / dt, 100.0 * r[1] / HZ / dt, r[2], r[3]))
print('# new processes/min (comm <- parent): total %.1f/min' % (sum(new.values()) * 60 / dt))
for k, v in new.most_common(14):
    print('   %6.1f  %-16s <- %-16s %s' % (v * 60 / dt, k[0][:16], k[1][:16], cmds[k][:80]))
out = subprocess.run(['journalctl', '--since', '@%d' % int(t0r), '--until', '@%d' % int(t1r), '-o', 'json',
                      '--output-fields=SYSLOG_IDENTIFIER,MESSAGE'], capture_output=True, text=True).stdout
c = collections.Counter(); acts = collections.Counter(); n = 0
for l in out.splitlines():
    try:
        d = json.loads(l)
    except Exception:
        continue
    n += 1
    c[d.get('SYSLOG_IDENTIFIER')] += 1
    m = d.get('MESSAGE')
    if isinstance(m, str) and 'Triggered action' in m:
        acts[m.split("'")[1]] += 1
    if isinstance(m, str) and m.startswith('tor_status was called'):
        acts['(sdwdate-gui tor_status call)'] += 1
    if isinstance(m, str) and '### START: ### /usr/sbin/anondate-set' in m:
        acts['(anondate-set run)'] += 1
    if isinstance(m, str) and 'PREPARATION RESULT' in m:
        acts['(sdwdate PREPARATION RESULT line)'] += 1
w = t1r - t0r
print('# journal (system+user) entries/s %.2f in %.0fs; by identifier /min:' % (n / w, w))
print('   ' + ', '.join('%s=%.1f' % (k, v * 60 / w) for k, v in c.most_common(10)))
print('# events/min: ' + ', '.join('%s=%.1f' % (k, v * 60 / w) for k, v in acts.most_common(14)))
