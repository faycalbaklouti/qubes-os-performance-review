#!/usr/bin/python3
"""usage: synth.py WORKDIR      (dry run only)

Builds two synthetic result trees the way ab.sh, func.sh and launch.sh write them (counters through the real
abline.py), runs the real analyze.py on both and checks its tables and verdicts: 'separated' (the patch removes
nearly all per-event interrupts) must be claimed, 'overlap' (no real difference) must not.
"""
import json
import os
import random
import shutil
import subprocess
import sys

K = '/g/kit'
LOADS = [('idle', 0), ('motion', 3000), ('motionfast', 3000), ('keys', 500), ('term', 0)]
OVERLAP_NOISE = {('stock', 1): 10, ('stock', 2): 40, ('stock', 3): 25,
                 ('patched', 1): 20, ('patched', 2): 45, ('patched', 3): 15}


def dry(ok, name, detail):
    print('DRY %s %s: %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def snap(irq, vcs, sysc, ticks, alive=True):
    proc = {'utime': ticks, 'stime': ticks // 3, 'threads': 3, 'vcs': vcs + 40, 'nvcs': 9, 'main_vcs': vcs,
            'main_nvcs': 7, 'run_ns': ticks * 10 ** 7, 'wait_ns': 5000, 'slices': vcs + 50, 'syscr': sysc,
            'syscw': sysc // 2}
    return {'label': '', 't': 0.0, 'wall': 0.0, 'pid': 4242, 'irqs': ['120'], 'tck': 100, 'irq': {'120': irq},
            'irq_sum': irq, 'alive': alive, 'proc': proc if alive else None}


def window(motion, keys):
    return {'motion': motion, 'keys': keys, 'conf': [100, 100, 480, 320], 'delete': 0}


def build(root, mode):
    rnd = random.Random(7)
    shutil.rmtree(root, ignore_errors=True)
    ab, fn = os.path.join(root, 'dom0', 'ab'), os.path.join(root, 'dom0', 'func')
    for d in (ab, fn, os.path.join(root, 'dom0', 'screensaver')):
        os.makedirs(d)
    irq = vcs = sysc = ticks = agent = motion = keys = 0
    for pair in (1, 2, 3):
        for arm in (('stock', 'patched') if pair % 2 else ('patched', 'stock')):
            tag = 'p%d-%s' % (pair, arm)
            with open(os.path.join(ab, 'launch-%s.env' % tag), 'w') as f:
                f.write('QUBE=perf2bm-guid-1\nXID=%d\nARM=%s\nPID=4242\nIRQS="120"\nARM_SEEN=%s\nARGV_CHECK=MATCH\n'
                        'CONF_CHECK=MATCH\nENV_CHECK=MATCH\nCREDS_CHECK=MATCH\nCGROUP_MOVED=yes\nNS_BIND="/qubes-guid.%s on '
                        '/usr/bin/qubes-guid rw"\nROOT_NS_BINDS=0\n' % (10 + pair, arm, arm, arm))
            with open(os.path.join(ab, 'guid-%s.log' % tag), 'w') as f:
                f.write('Icon size: 128x128\nlibvchan_is_eof\n')
            for load, sent in LOADS:
                per = 1.0 if arm == 'stock' or mode == 'overlap' else 0.01
                noise = OVERLAP_NOISE[(arm, pair)] if mode == 'overlap' else rnd.randint(15, 30)
                d_irq = int(sent * per + noise + (120 if load == 'term' else 0))
                d_vcs = int(sent * (1 + per) + rnd.randint(20, 40))
                base = os.path.join(ab, 'w-%s-%s' % (tag, load))
                with open(base + '.d0b', 'w') as f:
                    json.dump(snap(irq, vcs, sysc, ticks), f)
                irq, vcs, sysc, ticks = irq + d_irq, vcs + d_vcs, sysc + 4 * sent + 50, ticks + 30
                with open(base + '.d0a', 'w') as f:
                    json.dump(snap(irq, vcs, sysc, ticks), f)
                recv = sent if load.startswith('motion') or load == 'keys' else 0
                with open(base + '.qb', 'w') as f:
                    f.write('AGENTIRQ pid=777 comm=qubes-gui sum=%d irqs=130:\n%s\n' % (agent, json.dumps(window(motion, keys))))
                agent += sent + 10
                if load.startswith('motion'):
                    motion += recv
                elif load == 'keys':
                    keys += recv
                with open(base + '.qa', 'w') as f:
                    f.write('AGENTIRQ pid=777 comm=qubes-gui sum=%d irqs=130:\n%s\n' % (agent, json.dumps(window(motion, keys))))
                with open(base + '.sent', 'w') as f:
                    f.write('SENT %s count=%d seconds=30 arm_seen=%s pid=4242\n' % (load, sent, arm))
                p = subprocess.run([sys.executable, K + '/dom0/abline.py', os.path.join(ab, 'ab.jsonl'), str(pair), arm,
                                    load, tag, base + '.d0b', base + '.d0a', base + '.qb', base + '.qa', base + '.sent'],
                                   capture_output=True, text=True)
                if p.returncode:
                    dry(False, 'abline.py %s %s' % (tag, load), p.stderr.strip())
    lines = []
    for arm in ('stock', 'patched'):
        for check in ('launch', 'window-create', 'window-content', 'resize-from-qube', 'close-from-dom0', 'tray-icon',
                      'paste-dom0-to-qube-big', 'pause-burst'):
            lines.append('FUNC check=%s arm=%s result=PASS synthetic' % (check, arm))
        lines.append('FUNC check=uprobes-paste-big arm=%s result=INFO UPROBES vwrite=40 vwrite_partial=%d' % (
            arm, 15 if arm == 'patched' else 0))
        for r in (1, 2, 3):
            lines.append('FUNC check=agent-restart-flood-r%d arm=%s result=INFO %s pid=4242' % (
                r, arm, 'exited' if arm == 'stock' else 'restarted'))
        with open(os.path.join(fn, 'guid-f-%s-last.log' % arm), 'w') as f:
            f.write('EOF\n' if arm == 'stock' else 'libvchan_is_eof\nFailed to connect to gui-agent\n')
    with open(os.path.join(fn, 'func.txt'), 'w') as f:
        f.write('\n'.join(lines) + '\n')
    with open(os.path.join(root, 'dom0', 'preflight.txt'), 'w') as f:
        f.write('GUID MATCH: dom0 runs the shipped binary the kit was built against (4.3.20-1.fc41)\n'
                'PKG qubes-gui-daemon-4.3.20-1.fc41.x86_64\n')
    for name, query, colours in (('state-after-off.txt', 'The screensaver is inactive', 27),
                                 ('state-after-restore.txt', 'The screensaver is active', 1)):
        with open(os.path.join(root, 'dom0', 'screensaver', name), 'w') as f:
            f.write('query: %s\nROOTCOLOURS distinct=%d sample=000000\n' % (query, colours))


def main():
    work = sys.argv[1]
    for mode in ('separated', 'overlap'):
        root = os.path.join(work, mode)
        build(root, mode)
        n = sum(1 for _ in open(os.path.join(root, 'dom0', 'ab', 'ab.jsonl')))
        dry(n == 30, 'abline.py wrote one JSON line per window (%s)' % mode, '%d lines' % n)
        p = subprocess.run([sys.executable, K + '/analyze.py', root], capture_output=True, text=True)
        out = p.stdout
        with open('/out/synthetic-%s-RESULTS-draft.md' % mode, 'w') as f:
            f.write(out + p.stderr)
        rows = [l for l in out.splitlines() if l.startswith('| motion |')]
        dry(p.returncode == 0 and len(rows) == 2, 'analyze.py runs and fills the motion rows (%s)' % mode,
            'rc=%d; %s' % (p.returncode, ' || '.join(rows)[:300]))
        if mode == 'separated':
            dry('CLAIM: with the patch' in out and 'IRQs lower with the patch (ranges do not overlap' in out,
                'analyze.py claims a clear difference only when the ranges are apart', [l for l in out.splitlines() if l.startswith('CLAIM')])
            dry("stock {'exited': 3}" in out and "patched {'restarted': 3}" in out,
                'analyze.py tallies the agent-restart outcomes per arm', [l for l in out.splitlines() if 'flood' in l])
            dry('only stock (1 kinds): `EOF`' in out, 'analyze.py lists guid log lines seen in one arm only',
                [l for l in out.splitlines() if l.startswith('- only')])
        else:
            dry('NOT CLAIMED' in out and 'motion IRQ ranges overlap' in out,
                'analyze.py refuses the claim when the ranges overlap', [l for l in out.splitlines() if l.startswith('CLAIM')])


if __name__ == '__main__':
    main()
