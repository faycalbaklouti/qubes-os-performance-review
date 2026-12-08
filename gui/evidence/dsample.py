# dom0 sampler (root): python3 - DUR pid,pid,...   (read-only /proc)
import sys, time, os
dur = float(sys.argv[1]); pids = sys.argv[2].split(',')
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    io = {}
    for l in open(f'/proc/{pid}/io'):
        k, x = l.split(':'); io[k] = int(x)
    return [int(st[11]), int(st[12]), v, n, io['syscr'], io['syscw'], io['wchar']]
def irqs():
    d = {}
    for l in open('/proc/interrupts'):
        if 'evtchn:' in l:
            f = l.split(); d[f[0]] = (sum(int(x) for x in f[1:] if x.isdigit()), f[-1])
    return d
a = {p: proc(p) for p in pids}; ia = irqs(); t0 = time.time(); time.sleep(dur); b = {p: proc(p) for p in pids}; ib = irqs(); dt = time.time() - t0
for p in pids:
    comm = open(f'/proc/{p}/comm').read().strip()
    d = [(y - x) / dt for x, y in zip(a[p], b[p])]
    print(f'  {comm:16s} pid={p:>8} usr={d[0]:5.1f}% sys={d[1]:5.1f}% vcsw/s={d[2]:6.0f} nvcsw/s={d[3]:5.0f} syscr/s={d[4]:6.0f} syscw/s={d[5]:6.0f} wchar/s={d[6]:9.0f}')
top = sorted(((ib[k][0] - ia.get(k, (0,))[0]) / dt, k, ib[k][1]) for k in ib)[-4:]
print('  top dom0 evtchn irq/s:', ', '.join(f'{k}{n}={r:.0f}' for r, k, n in reversed(top)))
