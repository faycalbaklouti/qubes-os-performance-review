# dom0 side (root): sample PIDs over absolute intervals. python3 - T0 a0:a1,b0:b1 pid,pid,...
import sys, time, os
T0 = float(sys.argv[1]); ivs = [tuple(map(float, x.split(':'))) for x in sys.argv[2].split(',')]; pids = sys.argv[3].split(',')
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    io = dict((k, int(v_)) for k, v_ in (l.split(':') for l in open(f'/proc/{pid}/io')))
    return [int(st[11]), int(st[12]), v + n, io['syscr'], io['syscw'], io['wchar']]
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
for a, b in ivs:
    until(T0 + a); s0 = [proc(p) for p in pids]; t0 = time.time()
    until(T0 + b); s1 = [proc(p) for p in pids]; dt = time.time() - t0
    line = f'[{a:.0f},{b:.0f}]'
    for p, x0, x1 in zip(pids, s0, s1):
        d = [(y - x) / dt for x, y in zip(x0, x1)]
        comm = open(f'/proc/{p}/comm').read().strip()
        line += f' | {comm} usr={d[0]:4.1f}% sys={d[1]:4.1f}% wk/s={d[2]:5.0f} syscr/s={d[3]:5.0f} syscw/s={d[4]:5.0f} wchar/s={d[5]:6.0f}'
    print(line, flush=True)
