# in-qube sampler (root): python3 - DUR name1,name2,...   (read-only /proc)
import sys, time, struct, os
dur = float(sys.argv[1]); names = sys.argv[2].split(',')
def pids_by(name):
    r = []
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                if open(f'/proc/{p}/comm').read().strip() == name: r.append(p)
            except OSError: pass
    return r
P = {n: pids_by(n) for n in names}
ag = pids_by('qubes-gui')[0]; xo = pids_by('Xorg')[0]
ctl = None
for line in open(f'/proc/{ag}/maps'):
    if line.rstrip().endswith('/dev/xen/gntalloc'):
        p = line.split(); a = int(p[0].split('-')[0], 16)
        with open(f'/proc/{ag}/mem', 'rb') as m:
            m.seek(a); d = m.read(24)
        if struct.unpack('<HH', d[16:20]) == (12, 12): ctl = a; break
def ring():
    with open(f'/proc/{ag}/mem', 'rb') as m:
        m.seek(ctl); return struct.unpack('<IIII', m.read(16))
def proc(pid):
    try:
        st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
        v = n = 0
        for t in os.listdir(f'/proc/{pid}/task'):
            for l in open(f'/proc/{pid}/task/{t}/status'):
                if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
                elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
        io = {}
        for l in open(f'/proc/{pid}/io'):
            k, x = l.split(':'); io[k] = int(x)
        return [int(st[11]), int(st[12]), v, n, io['syscr'], io['syscw']]
    except OSError:
        return [0] * 6
def irq(tag):
    s = 0
    for l in open('/proc/interrupts'):
        if tag in l: s += sum(int(x) for x in l.split()[1:] if x.isdigit())
    return s
def gmaps():
    s = {}
    for line in open(f'/proc/{xo}/maps'):
        if line.rstrip().endswith('/dev/xen/gntalloc'):
            p = line.split(); a, b = (int(x, 16) for x in p[0].split('-')); s[int(p[2], 16)] = b - a
    return s
base = gmaps(); r0 = ring(); s0 = {n: [proc(p) for p in P[n]] for n in names}; i0 = irq('evtchn:qubes-gui'); t0 = time.time()
newk = {}
while time.time() - t0 < dur:
    time.sleep(0.01); tt = time.time()
    for k, v in gmaps().items():
        if k not in base and k not in newk: newk[k] = (tt, v)
r1 = ring(); s1 = {n: [proc(p) for p in P[n]] for n in names}; i1 = irq('evtchn:qubes-gui'); dt = time.time() - t0
print(f'dt={dt:.1f}s agent->guid bytes/s={((r1[3]-r0[3])&0xffffffff)/dt:.0f} (={((r1[3]-r0[3])&0xffffffff)/dt/28:.0f} MSG_SHMIMAGE-equiv/s)  guid->agent bytes/s={((r1[1]-r0[1])&0xffffffff)/dt:.0f}  agent evtchn irq/s={(i1-i0)/dt:.0f}')
for n in names:
    for a, b, p in zip(s0[n], s1[n], P[n]):
        d = [(y - x) / dt for x, y in zip(a, b)]
        print(f'  {n:16s} pid={p:>6} usr={d[0]:5.1f}% sys={d[1]:5.1f}% vcsw/s={d[2]:6.0f} nvcsw/s={d[3]:5.0f} syscr/s={d[4]:6.0f} syscw/s={d[5]:6.0f}')
if len(newk) >= 2:
    ks = sorted(newk); span = newk[ks[-1]][0] - newk[ks[0]][0]
    from collections import Counter
    print(f'  Xorg gntalloc: {len(newk)} transient mappings seen, index advance {(ks[-1]-ks[0])/span/1e6:.1f} MB/s ({(ks[-1]-ks[0])/4096/span:.0f} pages/s); sizes(pages:count) {sorted(Counter(v//4096 for _, v in newk.values()).items(), key=lambda x:-x[1])[:6]}')
else:
    print(f'  Xorg gntalloc: {len(newk)} transient mappings seen')
gm = gmaps(); print(f'  Xorg live gntalloc mappings={len(gm)} pages={sum(gm.values())//4096}')
