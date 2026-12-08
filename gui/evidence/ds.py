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
# dom0 side (root): per-phase sampler of qubes-guid / Xorg / xfwm4 plus a pixel probe for the latency phase.
import sys, time, os, subprocess
T0 = float(sys.argv[1]); guid, xorg, xfwm = sys.argv[2].split(',')
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    io = dict((k, int(v_)) for k, v_ in (l.split(':') for l in open(f'/proc/{pid}/io')))
    return [int(st[11]), int(st[12]), v, n, io['syscr'], io['syscw'], io['wchar']]
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
out = []
for name, st, du, *_ in PH:
    if name == 'latency':
        continue
    a0 = st + 4; a1 = st + du - 4
    until(T0 + a0); s0 = [proc(p) for p in (guid, xorg, xfwm)]; t0 = time.time()
    until(T0 + a1); s1 = [proc(p) for p in (guid, xorg, xfwm)]; dt = time.time() - t0
    line = f'{name:11s}'
    for lab, a, b in zip(('guid', 'dXorg', 'xfwm4'), s0, s1):
        d = [(y - x) / dt for x, y in zip(a, b)]
        line += f' | {lab} usr={d[0]:4.1f}% sys={d[1]:4.1f}% vcsw={d[2]:5.0f} nvcsw={d[3]:4.0f} syscr={d[4]:5.0f} syscw={d[5]:5.0f}'
    out.append(line)
print('\n'.join(out), flush=True)
