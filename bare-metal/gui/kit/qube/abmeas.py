# measure an Xorg pid for DUR s: CPU usr/sys, wakeups, gntalloc churn (read-only /proc)
import sys, time, os
xo, dur, label = sys.argv[1], float(sys.argv[2]), sys.argv[3]
tp = sys.argv[4] if len(sys.argv) > 4 else None
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    return [int(st[11]), int(st[12]), v + n, int(st[7])]
def gmaps():
    s = {}
    for line in open(f'/proc/{xo}/maps'):
        if line.rstrip().endswith('/dev/xen/gntalloc'):
            p = line.split(); a, b = (int(x, 16) for x in p[0].split('-')); s[int(p[2], 16)] = b - a
    return s
b0 = gmaps(); x0 = proc(xo); t0p = proc(tp) if tp else [0] * 4; t0 = time.time(); newk = {}
while time.time() - t0 < dur:
    time.sleep(0.01)
    for k, v in gmaps().items():
        if k not in b0 and k not in newk: newk[k] = (time.time(), v)
x1 = proc(xo); t1p = proc(tp) if tp else [0] * 4; dt = time.time() - t0; live = gmaps()
if len(newk) >= 2:
    ks = sorted(newk); span = max(newk[ks[-1]][0] - newk[ks[0]][0], 0.01)
    g = f'{len(newk)} new gntalloc mappings seen, index advance {(ks[-1]-ks[0])/span/1e6:.1f} MB/s'
else:
    g = f'{len(newk)} new gntalloc mappings seen'
print(f'{label}: dt={dt:.1f}s Xorg usr={(x1[0]-x0[0])/dt:.1f}% sys={(x1[1]-x0[1])/dt:.1f}% wakeups/s={(x1[2]-x0[2])/dt:.0f} minflt/s={(x1[3]-x0[3])/dt:.0f} '
      f'| terminal usr+sys={(t1p[0]+t1p[1]-t0p[0]-t0p[1])/dt:.1f}% | {g} | live gntalloc mappings={len(live)} pages={sum(live.values())//4096}', flush=True)
