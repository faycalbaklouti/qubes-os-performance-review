#!/usr/bin/python3
# pb-dom0mgmt: issue N read-only Admin API calls and report per-call wakeups/CPU of qubesd, virtxend, xenstored
# usage: burst.py N method dest [arg]
import os, socket, sys, time

TCK = os.sysconf('SC_CLK_TCK')


def pidof(name):
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                c = open('/proc/%s/cmdline' % p, 'rb').read().split(b'\0')
            except OSError:
                continue
            if any(x.endswith(name.encode()) for x in c[:2]):
                return int(p)


def snap(pid):
    cs = cpu = 0
    for t in os.listdir('/proc/%d/task' % pid):
        try:
            st = open('/proc/%d/task/%s/status' % (pid, t)).read()
            f = open('/proc/%d/task/%s/stat' % (pid, t)).read().rsplit(')', 1)[1].split()
        except OSError:
            continue
        for line in st.splitlines():
            if line.startswith(('voluntary_ctxt', 'nonvoluntary_ctxt')):
                cs += int(line.split()[1])
        cpu += int(f[11]) + int(f[12])
    return cs, cpu


def call(method, dest, arg=''):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect('/var/run/qubesd.sock')
    s.sendall(('%s+%s dom0 name %s\0' % (method, arg, dest)).encode())
    s.shutdown(socket.SHUT_WR)
    data = b''
    while True:
        d = s.recv(65536)
        if not d:
            break
        data += d
    s.close()
    return data


n = int(sys.argv[1])
method, dest = sys.argv[2], sys.argv[3]
arg = sys.argv[4] if len(sys.argv) > 4 else ''
pids = {k: pidof(v) for k, v in (('qubesd', 'qubesd'), ('virtxend', 'virtxend'), ('xenstored', 'xenstored'))}
s0 = {k: snap(p) for k, p in pids.items()}
t0 = time.perf_counter()
for i in range(n):
    r = call(method, dest, arg)
el = time.perf_counter() - t0
s1 = {k: snap(p) for k, p in pids.items()}
print('%s %s x%d: %.2f ms/call, status=%r; per call: %s' % (
    method, dest, n, el * 1000 / n, r[:1],
    ', '.join('%s %.1f ctxsw %.2f ms cpu' % (k, (s1[k][0] - s0[k][0]) / n, (s1[k][1] - s0[k][1]) * 1000.0 / TCK / n) for k in pids)))
