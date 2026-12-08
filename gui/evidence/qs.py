# shared phase schedule (seconds from T0): name, start, dur, fps, nrect, rw, rh
PH = [
 ('idle',      0, 20,   0,   0,   0,   0),
 ('1rect@10',  25, 20,  10,   1, 100,  20),
 ('50rect@10', 50, 20,  10,  50,   8,  16),
 ('200rect@10',75, 20,  10, 200,   8,  16),
 ('full@30',  100, 20,  30,   1, 800, 600),
 ('1rect@100',125, 20, 100,   1,  40,  16),
 ('latency',  150, 24,   0,   0,   0,   0),
]
END = 180
# qube side (root): per-phase sampler; read-only /proc.
import sys, time, struct, os
T0 = float(sys.argv[1])
def pid_of(name):
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                if open(f'/proc/{p}/comm').read().strip() == name: return p
            except OSError: pass
ag = pid_of('qubes-gui'); xo = pid_of('Xorg')
ctl = None
for line in open(f'/proc/{ag}/maps'):
    if line.rstrip().endswith('/dev/xen/gntalloc'):
        a = int(line.split()[0].split('-')[0], 16)
        with open(f'/proc/{ag}/mem', 'rb') as m:
            m.seek(a); d = m.read(24)
        if struct.unpack('<HH', d[16:20]) == (12, 12): ctl = a; break
def ring():
    with open(f'/proc/{ag}/mem', 'rb') as m:
        m.seek(ctl); return struct.unpack('<IIII', m.read(16))
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    io = dict((k, int(v_)) for k, v_ in (l.split(':') for l in open(f'/proc/{pid}/io')))
    return [int(st[11]), int(st[12]), v, n, io['syscr'], io['syscw']]
def irq():
    return sum(sum(int(x) for x in l.split()[1:] if x.isdigit()) for l in open('/proc/interrupts') if 'evtchn:qubes-gui' in l)
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
out = []
for name, st, du, *_ in PH:
    a0 = st + 4; a1 = st + du - 4
    until(T0 + a0); r0 = ring(); s0 = [proc(ag), proc(xo)]; i0 = irq(); t0 = time.time()
    until(T0 + a1); r1 = ring(); s1 = [proc(ag), proc(xo)]; i1 = irq(); dt = time.time() - t0
    up = ((r1[3] - r0[3]) & 0xffffffff) / dt; dn = ((r1[1] - r0[1]) & 0xffffffff) / dt
    line = f'{name:11s} agent->guid {up:8.0f} B/s ({up/28:6.0f} msg/s) guid->agent {dn:6.0f} B/s irq/s={(i1-i0)/dt:5.0f}'
    for lab, a, b in (('agent', s0[0], s1[0]), ('qXorg', s0[1], s1[1])):
        d = [(y - x) / dt for x, y in zip(a, b)]
        line += f' | {lab} usr={d[0]:4.1f}% sys={d[1]:4.1f}% vcsw={d[2]:5.0f} nvcsw={d[3]:4.0f} syscw={d[5]:5.0f}'
    out.append(line)
print('\n'.join(out))
