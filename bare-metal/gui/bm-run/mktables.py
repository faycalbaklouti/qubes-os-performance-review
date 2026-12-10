#!/usr/bin/python3
# usage: mktables.py RESULTS-DIR   -> markdown tables for gui/RESULTS.md from the kit's results.json
# (mean [min-max] over valid windows, run counts, patched-vs-stock change, per-window detail)
import json, sys

d = json.load(open(sys.argv[1] + '/results.json'))
T = d['table']
LOADS = ['idle', 'term', 'gtkimg', 'browser']


def f(s, digits=2):
    if not s:
        return '-'
    if s['n'] == 1:
        return '%.*f' % (digits, s['mean'])
    return '%.*f [%.*f-%.*f]' % (digits, s['mean'], digits, s['min'], digits, s['max'])


def change(arms, key):
    s, p = arms.get('stock', {}).get(key), arms.get('patched', {}).get(key)
    if not s or not p or s['mean'] <= 0 or max(s['mean'], p['mean']) < 0.05:
        return '-'
    return '%+.0f %%' % (100.0 * (p['mean'] - s['mean']) / s['mean'])


def churn(mode, load, arm):
    ws = [w for w in d['windows'] if w.get('valid') and w['mode'] == mode and w['workload'] == load and w['variant'] == arm]
    rates = [w['churn'] for w in ws if w.get('new_maps', 0) >= 2]
    if not rates:
        return 'none seen' if all(w.get('new_maps', 0) == 0 for w in ws) else 'no rate'
    cell = f({'n': len(rates), 'mean': sum(rates) / len(rates), 'min': min(rates), 'max': max(rates)}, 1)
    return cell if len(rates) == len(ws) else '%s (%d of %d windows)' % (cell, len(rates), len(ws))


def work(load, a):
    if load == 'term':
        return 'terminal CPU ' + f(a.get('work_cpu'), 1)
    if load in ('gtkimg', 'browser'):
        return f(a.get('fps'), 1) + ' frames/s'
    return '-'


for mode, title in (('e2e', 'Real GUI session, windows mapped in dom0 (e2e)'), ('private', 'Lab method, private Xorg :1 in the qube (private)')):
    print('### %s\n' % title)
    cols = ['Load', 'Driver', 'Valid windows', 'Qube Xorg CPU %', 'Xorg kernel %', 'New grant mappings seen (10 ms poll)',
            'Grant churn MB/s', 'Live grant mappings', 'Same-work measure']
    if mode == 'e2e':
        cols += ['dom0 Xorg CPU %', 'qubes-guid CPU %']
    print('| ' + ' | '.join(cols) + ' |')
    print('|' + '---|' * len(cols))
    for load in LOADS:
        t = T.get('%s/%s' % (mode, load))
        if not t:
            print('| %s | (no valid windows) |' % load)
            continue
        for arm in ('stock', 'patched'):
            a = t['arms'].get(arm)
            if not a:
                continue
            row = [load, arm, str((a.get('xorg_cpu') or {}).get('n', 0)), f(a.get('xorg_cpu')), f(a.get('xorg_sys')),
                   f(a.get('new_maps'), 0), churn(mode, load, arm), f(a.get('live_maps'), 0), work(load, a)]
            if mode == 'e2e':
                row += [f(a.get('dom0_xorg')), f(a.get('guid'))]
            print('| ' + ' | '.join(row) + ' |')
        arms = t['arms']
        row = [load, 'change', '', change(arms, 'xorg_cpu'), change(arms, 'xorg_sys'), '', '', '', '']
        if mode == 'e2e':
            row += [change(arms, 'dom0_xorg'), change(arms, 'guid')]
        print('| ' + ' | '.join(row) + ' |')
    print()
    print('Verdicts (kit rules, TEST-PLAN.md):\n')
    for load in LOADS:
        t = T.get('%s/%s' % (mode, load))
        if not t:
            continue
        v = t['verdicts']
        print('- %s: runs %s; same work %s; grant churn %s; Xorg CPU %s; Xorg kernel time %s%s.' % (
            load, v['runs'], v['same_work'], v['mechanism'], v['xorg_cpu'], v['xorg_sys'],
            ('; ' + v['dom0']) if 'dom0' in v else ''))
    print()

print('<details><summary>Every measurement window (in run order)</summary>\n')
print('| Window | Valid | Loaded driver | Xorg CPU % | kernel % | maps seen | churn MB/s | live maps | workload CPU % | frames/s | dom0 Xorg % | guid % | visible colours |')
print('|---|---|---|---|---|---|---|---|---|---|---|---|---|')
for w in d['windows']:
    def g(k, fmt='%.2f'):
        v = w.get(k)
        return '-' if v is None else (fmt % v if isinstance(v, (int, float)) else str(v))
    print('| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
        w['tag'], 'yes' if w.get('valid') else 'NO: ' + '; '.join(w.get('problems', [])),
        (w.get('loaded_sha256') or '-')[:8], g('xorg_cpu'), g('xorg_sys'), g('new_maps', '%d'),
        g('churn', '%.1f') if w.get('new_maps', 0) >= 2 else ('none seen' if w.get('new_maps', 0) == 0 else 'no rate'),
        g('live_maps', '%d'), g('work_cpu', '%.1f'), g('fps', '%.1f'), g('dom0_xorg'), g('guid'), g('visible', '%s')))
print('\n</details>')
