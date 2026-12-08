#!/usr/bin/python3
# pb-dom0mgmt: measure the marginal cost of ONE extra admin.vm.Stats subscriber (read-only).
# Phase A: T s idle baseline; Phase B: T s with our subscription. Reports qubesd/xenstored/virtxend deltas.
import os, socket, sys, time, select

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


T = float(sys.argv[1])
pids = {k: pidof(k) for k in ('qubesd', 'xenstored', 'virtxend')}


def measure(fn):
    s0 = {k: snap(p) for k, p in pids.items()}
    t0 = time.monotonic()
    extra = fn()
    el = time.monotonic() - t0
    s1 = {k: snap(p) for k, p in pids.items()}
    return ', '.join('%s %.2f wk/s %.3f%%cpu' % (k, (s1[k][0] - s0[k][0]) / el, (s1[k][1] - s0[k][1]) * 100.0 / TCK / el) for k in pids) + (' ' + extra if extra else '')


def idle():
    time.sleep(T)
    return ''


def sub():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect('/var/run/qubesd.sock')
    s.sendall(b'admin.vm.Stats+ dom0 name dom0\0')
    s.shutdown(socket.SHUT_WR)
    end = time.monotonic() + T
    data = b''
    while time.monotonic() < end:
        r, _, _ = select.select([s], [], [], max(0, end - time.monotonic()))
        if r:
            d = s.recv(65536)
            if not d:
                break
            data += d
    s.close()
    return 'events=%d bytes=%d' % (data.count(b'vm-stats'), len(data))


print('baseline   :', measure(idle))
print('+1 Stats   :', measure(sub))
print('baseline   :', measure(idle))
