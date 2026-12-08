# qube side (root): A/B of dummyqbs_drv.so builds under a GTK3 terminal workload.  python3 /tmp/ab.py T0
import os, sys, time, struct, subprocess
T0 = float(sys.argv[1])
DRV = '/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so'
VARIANTS = [('installed', None), ('rebuilt-stock', '/tmp/dummyqbs_drv.stock.so'), ('rebuilt-patched', '/tmp/dummyqbs_drv.patched.so')]
SLOT = 200   # per variant: restart, start terminal at +70, measure +110..+160
log = open('/tmp/ab.log', 'a', buffering=1)
def P(*a): print(*a, file=log, flush=True)
def until(t):
    d = t - time.time()
    if d > 0: time.sleep(d)
def pid_of(name):
    for p in os.listdir('/proc'):
        if p.isdigit():
            try:
                if open(f'/proc/{p}/comm').read().strip() == name: return p
            except OSError: pass
def proc(pid):
    st = open(f'/proc/{pid}/stat').read().rsplit(')', 1)[1].split()
    v = n = 0
    for t in os.listdir(f'/proc/{pid}/task'):
        for l in open(f'/proc/{pid}/task/{t}/status'):
            if l.startswith('voluntary_ctxt'): v += int(l.split()[1])
            elif l.startswith('nonvoluntary_ctxt'): n += int(l.split()[1])
    return [int(st[11]), int(st[12]), v, n]
def ctl_page(ag):
    for line in open(f'/proc/{ag}/maps'):
        if line.rstrip().endswith('/dev/xen/gntalloc'):
            a = int(line.split()[0].split('-')[0], 16)
            with open(f'/proc/{ag}/mem', 'rb') as m:
                m.seek(a); d = m.read(24)
            if struct.unpack('<HH', d[16:20]) == (12, 12): return a
def ring(ag, ctl):
    with open(f'/proc/{ag}/mem', 'rb') as m:
        m.seek(ctl); return struct.unpack('<IIII', m.read(16))
def gmaps(xo):
    s = {}
    for line in open(f'/proc/{xo}/maps'):
        if line.rstrip().endswith('/dev/xen/gntalloc'):
            p = line.split(); a, b = (int(x, 16) for x in p[0].split('-')); s[int(p[2], 16)] = b - a
    return s
loop = 'while :; do date; ls -l /usr/bin | head -40; sleep 0.05; done'
for i, (name, so) in enumerate(VARIANTS):
    base = T0 + i * SLOT
    until(base)
    subprocess.run(['umount', DRV], stderr=subprocess.DEVNULL)
    if so:
        subprocess.run(['mount', '--bind', so, DRV], check=True)
    subprocess.run(['systemctl', 'restart', 'qubes-gui-agent'])
    until(base + 70)
    term = subprocess.Popen(['runuser', '-u', 'user', '--', 'env', 'DISPLAY=:0', 'xfce4-terminal', '--disable-server',
                             '-T', 'pbgui-ab', '--geometry', '160x50', '-x', 'bash', '-c', loop],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    until(base + 110)
    ag, xo = pid_of('qubes-gui'), pid_of('Xorg'); tp = pid_of('xfce4-terminal')
    ctl = ctl_page(ag)
    b0 = gmaps(xo); r0 = ring(ag, ctl); x0 = proc(xo); a0 = proc(ag); t0p = proc(tp) if tp else [0]*4; tt0 = time.time()
    newk = {}
    while time.time() < base + 160:
        time.sleep(0.01)
        for k, v in gmaps(xo).items():
            if k not in b0 and k not in newk: newk[k] = (time.time(), v)
    r1 = ring(ag, ctl); x1 = proc(xo); a1 = proc(ag); t1p = proc(tp) if tp else [0]*4; dt = time.time() - tt0
    live = gmaps(xo)
    if len(newk) >= 2:
        ks = sorted(newk); span = max(newk[ks[-1]][0] - newk[ks[0]][0], 0.01)
        g = f'{len(newk)} transient gntalloc mappings, index advance {(ks[-1]-ks[0])/span/1e6:.1f} MB/s'
    else:
        g = f'{len(newk)} transient gntalloc mappings'
    P(f'{name}: dt={dt:.1f}s msgs/s={((r1[3]-r0[3])&0xffffffff)/dt/28:.1f} '
      f'Xorg usr={(x1[0]-x0[0])/dt:.1f}% sys={(x1[1]-x0[1])/dt:.1f}% wk/s={(x1[2]+x1[3]-x0[2]-x0[3])/dt:.0f} '
      f'agent usr+sys={(a1[0]+a1[1]-a0[0]-a0[1])/dt:.1f}% term usr+sys={(t1p[0]+t1p[1]-t0p[0]-t0p[1])/dt:.1f}% | {g} | live gntalloc mappings={len(live)} pages={sum(live.values())//4096}')
    term.terminate()
    try: term.wait(5)
    except Exception: term.kill()
subprocess.run(['umount', DRV], stderr=subprocess.DEVNULL)
subprocess.run(['systemctl', 'restart', 'qubes-gui-agent'])
P('ab done')
