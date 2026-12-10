#!/usr/bin/python3
# usage: make_synthetic.py OUTDIR
# Writes two synthetic results directories in the exact formats the kit produces (OUTDIR/clean and
# OUTDIR/faulty) so analyze.py can be checked without a Qubes host. The ABMEAS lines use the f-string of
# the lab's abmeas.py; the d0check lines use the format of the lab's d0check.py.
import os
import random
import sys

SHA = {'stock': '960ee30188c71c100108f6ac3d5464588e442f8cba7062fea0f908e92e62ebba',
       'patched': 'ad6637bde54cac1c5e27327c379b4c8c182690e5cebbc34da7b455b471110e72'}
PROFILE = {
    'idle': {'stock': (0.05, 0.03, 0, 0.0), 'patched': (0.05, 0.03, 0, 0.0), 'work': 0.0, 'fps': None},
    'term': {'stock': (1.60, 0.85, 80, 31.3), 'patched': (1.35, 0.10, 0, 0.0), 'work': 0.8, 'fps': None},
    'gtkimg': {'stock': (4.00, 2.20, 900, 110.5), 'patched': (3.30, 0.30, 0, 0.0), 'work': 9.0, 'fps': 30.0},
    'browser': {'stock': (2.00, 0.50, 0, 0.0), 'patched': (2.02, 0.50, 0, 0.0), 'work': 12.0, 'fps': 30.0},
}


def abmeas_line(label, dt, usr, sys_, wakeups, work, newk, churn, live, pages):
    g = f'{newk} new gntalloc mappings seen, index advance {churn:.1f} MB/s' if newk >= 2 else f'{newk} new gntalloc mappings seen'
    return (f'{label}: dt={dt:.1f}s Xorg usr={usr:.1f}% sys={sys_:.1f}% wakeups/s={wakeups:.0f} minflt/s={0:.0f} '
            f'| terminal usr+sys={work:.1f}% | {g} | live gntalloc mappings={live} pages={pages}')


def window(rng, mode, wl, variant, tag, t, faults):
    usr, sys_, newk, churn = PROFILE[wl][variant]
    usr *= rng.uniform(0.97, 1.03)
    sys_ *= rng.uniform(0.97, 1.03)
    churn *= rng.uniform(0.98, 1.02)
    newk = int(newk * rng.uniform(0.9, 1.1))
    work = PROFILE[wl]['work'] * rng.uniform(0.97, 1.03)
    fps = PROFILE[wl]['fps']
    if tag in faults.get('slow_fps', ()):
        fps *= 0.85
    sha = SHA['stock'] if tag in faults.get('wrong_driver', ()) else SHA[variant]
    match = 'no' if tag in faults.get('wrong_driver', ()) else 'yes'
    pid = 4000 + int(t) % 1000
    lines = ['WINDOW mode=%s workload=%s variant=%s tag=%s start=2026-12-11T10:00:00Z' % (mode, wl, variant, tag)]
    if mode == 'e2e':
        lines.append('SWAP variant=%s old_xorg=%d new_xorg=%d' % (variant, pid - 1, pid))
    else:
        lines.append('XORG1 pid=%d log=/tmp/perf2bm/run/private/Xorg.1.log driver_load_lines=1 EE_lines=7' % pid)
    lines.append('DRIVER xorg_pid=%d xorg_start=1796900000 mapped_path=/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so '
                 'loaded_sha256=%s expected_sha256=%s match=%s bind_mounted=yes' % (pid, sha, SHA[variant], match))
    lines.append('WORKLOAD started=%s display=:0 pid=%s' % (wl, '-' if wl == 'idle' else str(pid + 50)))
    lines.append('ABMEAS ' + abmeas_line(variant, 40.0, usr, sys_, 15, work, newk, churn,
                                         71 if variant == 'stock' else 1, 1214 if variant == 'stock' else 1128))
    tck = 100
    u0, s0 = 1000, 500
    u1, s1 = u0 + round(usr * 40.0 * tck / 100), s0 + round(sys_ * 40.0 * tck / 100)
    lines.append('XTICKS xorg_pid=%d clk_tck=%d t0=%.3f utime0=%d stime0=%d t1=%.3f utime1=%d stime1=%d'
                 % (pid, tck, t, u0, s0, t + 40.0, u1, s1))
    if fps:
        lines.append('WORK workload=%s pid=%d frames0=100 frames1=%d t0=%.3f t1=%.3f' % (wl, pid + 50, 100 + round(fps * 40), t, t + 40))
    else:
        lines.append('WORK workload=%s pid=%s frames0=na frames1=na t0=%.3f t1=%.3f' % (wl, '-' if wl == 'idle' else pid + 50, t, t + 40))
    if mode == 'e2e':
        lines.append('DOM0 dt=40.0s dom0-Xorg usr=%.2f%% sys=%.2f%% cs/s=120 | qubes-guid usr=0.30%% sys=0.20%% cs/s=40'
                     % (0.9 * rng.uniform(0.95, 1.05), 0.4))
        if wl != 'idle':
            lines.append('VISIBLE window=0x1c00012 title=[perf2bm-gui-1]_perf2bm-%s size=960x600 colours=%d crc=0badf00d'
                         % (wl, 3 if tag in faults.get('blank', ()) else 400))
    lines.append('WORKLOAD stopped')
    lines.append('END tag=%s end=2026-12-11T10:01:40Z' % tag)
    return lines


def ab_log(rng, mode, workloads, pairs, faults):
    out = ['RUN mode=%s qube=perf2bm-gui-1 workloads=%s pairs=%d seconds=40 warmup=30 order=stock,patched' % (mode, ','.join(workloads), pairs)]
    t = 1796900000.0
    for wl in workloads:
        for pair in range(1, pairs + 1):
            for v in ('stock', 'patched'):
                tag = '%s-%s-%d-%s' % (mode, wl, pair, v)
                out += window(rng, mode, wl, v, tag, t, faults)
                t += 100
    out.append('AB-DONE mode=%s end=2026-12-11T11:00:00Z' % mode)
    return '\n'.join(out) + '\n'


def d0check(variant, faults):
    argb = '2266cc' if not (variant == 'patched' and 'argb' in faults) else '000000'
    rows = [
        ('0x1c00191', '', 520, 340, 2, 0, [(8, 8, '11aa33'), (260, 170, '11aa33'), (512, 332, '11aa33'), (110, 110, '3355ff')], ''),
        ('0x1c00193', '', 300, 220, 2, 0, [(8, 8, argb), (150, 110, argb), (292, 212, argb), (110, 110, argb)], ''),
        ('0x1c00199', '', 240, 140, 2, 1, [(8, 8, 'cc8800'), (120, 70, 'cc8800'), (232, 132, 'cc8800'), (110, 110, 'cc8800')], ''),
        ('0x1c0019d', '', 240, 160, 2, 0, [(8, 8, '9933cc'), (120, 80, '9933cc'), (232, 152, '11aa33'), (110, 110, '9933cc')], ''),
        ('0x1c001a0', '', 22, 22, 2, 0, [(8, 8, '000000'), (11, 11, '000000'), (14, 14, '000000')], ' colours:000000 x484'),
        ('0x1c001a4', '', 24, 24, 2, 0, [(8, 8, '6b6b6b'), (11, 11, '6b6b6b'), (14, 14, 'bdbdbd')], ' colours:6b6b6b x288,bdbdbd x288'),
        ('0x1c001a9', '', 800, 500, 2, 0, [(8, 8, 'f6f5f4'), (400, 250, '000000'), (792, 492, '7e8182'), (110, 110, '000000')], ''),
    ]
    lines = []
    for wid, name, w, h, m, o, samples, hist in rows:
        lines.append('0x%07x %-14s %4dx%-4d map=%d or=%d ' % (int(wid, 16), name, w, h, m, o) +
                     ' '.join('(%d,%d)=%s' % s for s in samples) + hist)
    lines.append('VISIBLE window=0x1c001a9 title=[perf2bm-gui-1]_perf2bm-wc-term size=800x500 colours=212 crc=12345678')
    return '\n'.join(lines) + '\n'


def qstate(variant):
    grants = ('granted mappings: 76, pages 1150, by size (pages:count) [(1, 68), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (715, 1)]'
              if variant == 'stock' else
              'granted mappings: 7, pages 1063, by size (pages:count) [(1, 2), (33, 1), (38, 1), (65, 1), (173, 1), (715, 1)]')
    return ('Xorg pid 2345 driver: /usr/lib64/xorg/modules/drivers/dummyqbs_drv.so sha256(mapped file)=0123456789abcdef\n'
            + grants + '\nXorg log: cant-dump-no-grant=0 not-realized=0 grant-alloc-fail=0 invalid-dim=0\n'
            'agent: pid 2400 failed-dump-lines=0\n')


def scenario(base, faults, restored):
    rng = random.Random(7)
    os.makedirs(os.path.join(base, 'dom0', 'wincheck'), exist_ok=True)
    with open(os.path.join(base, 'ab-e2e.log'), 'w') as f:
        f.write(ab_log(rng, 'e2e', ['idle', 'term', 'gtkimg', 'browser'], 3, faults))
    with open(os.path.join(base, 'ab-private.log'), 'w') as f:
        f.write(ab_log(rng, 'private', ['term', 'gtkimg'], 3, faults))
    for v in ('stock', 'patched'):
        with open(os.path.join(base, 'dom0', 'wincheck', 'd0check-%s.txt' % v), 'w') as f:
            f.write(d0check(v, faults))
        with open(os.path.join(base, 'dom0', 'wincheck', 'qstate-%s.txt' % v), 'w') as f:
            f.write(qstate(v))
    if restored:
        with open(os.path.join(base, 'restore.txt'), 'w') as f:
            f.write('RESTORED unmounted=1 xorg_pid=2999 loaded_sha256=%s == rpm digest\n' %
                    'ef2ccd62454a73550f2802d4923d71a96f9d1ad8c322716171d95d637f14ac9f')


out = sys.argv[1]
scenario(os.path.join(out, 'clean'), {}, True)
scenario(os.path.join(out, 'faulty'), {'wrong_driver': ('e2e-term-2-patched',), 'slow_fps': ('e2e-browser-1-patched',
         'e2e-browser-2-patched', 'e2e-browser-3-patched'), 'blank': ('e2e-gtkimg-3-patched',), 'argb': True}, False)
print('synthetic results written to %s/clean and %s/faulty' % (out, out))
