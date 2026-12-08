import sys, time, struct, os
AG, XO, TE = sys.argv[1], sys.argv[2], sys.argv[3]; bursts = int(sys.argv[4]); bl = float(sys.argv[5]); gap = float(sys.argv[6])
ctl = None
for line in open(f'/proc/{AG}/maps'):
    if line.rstrip().endswith('/dev/xen/gntalloc'):
        p = line.split(); a, b = (int(x, 16) for x in p[0].split('-'))
        with open(f'/proc/{AG}/mem', 'rb') as m:
            m.seek(a); d = m.read(24)
        if struct.unpack('<HH', d[16:20]) == (12, 12): ctl = a; break
def ring():
    with open(f'/proc/{AG}/mem', 'rb') as m:
        m.seek(ctl); return struct.unpack('<IIII', m.read(16))
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    return int(st[11]), int(st[12]), v + n
def irq():
    for l in open('/proc/interrupts'):
        if 'evtchn:qubes-gui' in l:
            return sum(int(x) for x in l.split()[1:] if x.isdigit())
    return 0
def gmaps():
    s = set()
    for line in open(f'/proc/{XO}/maps'):
        if line.rstrip().endswith('/dev/xen/gntalloc'):
            s.add(int(line.split()[2], 16))
    return s
print("time     up_msg/s down_B/s agent_wk/s agent_irq/s Xorg_usr% Xorg_sys% Xorg_wk/s term% gnt_MB/s", flush=True)
for i in range(bursts):
    base = gmaps(); r0 = ring(); a0 = proc(AG); x0 = proc(XO); t0p = proc(TE); i0 = irq(); t0 = time.time()
    newk = {}
    while time.time() - t0 < bl:
        time.sleep(0.01)
        for k in gmaps() - base:
            newk.setdefault(k, time.time())
    r1 = ring(); a1 = proc(AG); x1 = proc(XO); t1p = proc(TE); i1 = irq(); dt = time.time() - t0
    if len(newk) >= 2:
        ks = sorted(newk); g = (ks[-1] - ks[0]) / max(newk[ks[-1]] - newk[ks[0]], 0.01) / 1e6
    else: g = 0.0
    m = ((r1[3] - r0[3]) & 0xffffffff) / dt / 28; dn = ((r1[1] - r0[1]) & 0xffffffff) / dt
    print(f'{time.strftime("%H:%M:%S")} {m:7.0f} {dn:8.0f} {(a1[2]-a0[2])/dt:9.0f} {(i1-i0)/dt:9.0f} {(x1[0]-x0[0])/dt:8.1f} {(x1[1]-x0[1])/dt:8.1f} {(x1[2]-x0[2])/dt:8.0f} {(t1p[0]+t1p[1]-t0p[0]-t0p[1])/dt:5.1f} {g:7.1f}', flush=True)
    time.sleep(gap)
