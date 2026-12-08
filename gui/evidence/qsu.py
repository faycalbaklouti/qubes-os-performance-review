# qube side (user, read-only /proc): sample agent/Xorg/app over absolute intervals. python3 - T0 a0:a1,b0:b1 appname
import sys, time, os
T0 = float(sys.argv[1]); ivs = [tuple(map(float, x.split(':'))) for x in sys.argv[2].split(',')]; app = sys.argv[3]
def pid_of(name):
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                if open(f'/proc/{p}/comm').read().strip() == name: return p
            except OSError: pass
def proc(pid):
    if not pid: return [0, 0, 0, 0]
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    return [int(st[11]), int(st[12]), v, n]
def irq():
    return sum(sum(int(x) for x in l.split()[1:] if x.isdigit()) for l in open('/proc/interrupts') if 'evtchn:qubes-gui' in l)
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
pids = {'agent': pid_of('qubes-gui'), 'qXorg': pid_of('Xorg'), app: pid_of(app)}
for a, b in ivs:
    until(T0 + a); s0 = {k: proc(p) for k, p in pids.items()}; i0 = irq(); t0 = time.time()
    until(T0 + b); s1 = {k: proc(p) for k, p in pids.items()}; i1 = irq(); dt = time.time() - t0
    line = f'[{a:.0f},{b:.0f}] agent_evtchn_irq/s={(i1-i0)/dt:6.1f}'
    for k in pids:
        d = [(y - x) / dt for x, y in zip(s0[k], s1[k])]
        line += f' | {k} usr={d[0]:4.1f}% sys={d[1]:4.1f}% wakeups/s={d[2]+d[3]:6.1f}'
    print(line, flush=True)
