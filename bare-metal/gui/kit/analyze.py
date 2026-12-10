#!/usr/bin/python3
# usage: analyze.py RESULTS-DIR
# Turns the collected logs (ab-private.log, ab-e2e.log, wincheck output, restore.txt) into the A/B table
# and the verdicts defined in TEST-PLAN.md. Markdown on stdout, all numbers in RESULTS-DIR/results.json.
import json
import os
import re
import statistics
import sys
import time

MIN_RUNS = 3
CPU_CHANGE = 10.0
WORK_CPU_REL, WORK_CPU_ABS = 0.15, 0.2
FPS_REL = 0.05
MIN_VISIBLE_COLOURS = 8
CHURN_WORKLOADS = ('term', 'gtkimg')
STATIC_WINDOWS = {
    (520, 340, 0): ('normal (resized, remapped, client pixmap at 110,110)', {(8, 8): '11aa33', (110, 110): '3355ff'}),
    (300, 220, 0): ('ARGB depth 32 (resized)', {(8, 8): '2266cc'}),
    (240, 140, 1): ('override-redirect (resized)', {(8, 8): 'cc8800'}),
    (240, 160, 0): ('shaped', {(8, 8): '9933cc'}),
}

RE = {
    'window': re.compile(r'^WINDOW mode=(\S+) workload=(\S+) variant=(\S+) tag=(\S+) start=(\S+)'),
    'driver': re.compile(r'^DRIVER xorg_pid=(\d+) .*?loaded_sha256=([0-9a-f]{64}) expected_sha256=(\S+) match=(\S+)'),
    'abmeas': re.compile(r'^ABMEAS (\S+): dt=([\d.]+)s Xorg usr=([\d.]+)% sys=([\d.]+)% wakeups/s=(\d+) minflt/s=(\d+) '
                         r'\| terminal usr\+sys=([\d.]+)% \| (\d+) new gntalloc mappings seen'
                         r'(?:, index advance ([\d.]+) MB/s)? \| live gntalloc mappings=(\d+) pages=(\d+)'),
    'xticks': re.compile(r'^XTICKS xorg_pid=(\d+) clk_tck=(\d+) t0=([\d.]+) utime0=(\d+) stime0=(\d+) '
                         r't1=([\d.]+) utime1=(\d+) stime1=(\d+)'),
    'work': re.compile(r'^WORK workload=(\S+) pid=(\S+) frames0=(\S+) frames1=(\S+) t0=([\d.]+) t1=([\d.]+)'),
    'dom0': re.compile(r'^DOM0 dt=([\d.]+)s (.*)$'),
    'dom0part': re.compile(r'(\S+) usr=([\d.]+)% sys=([\d.]+)% cs/s=(\d+)'),
    'visible': re.compile(r'^VISIBLE (.*)$'),
    'failed': re.compile(r'^WINDOW-FAILED tag=(\S+)'),
    'end': re.compile(r'^END tag=(\S+)'),
    'd0check': re.compile(r'^(0x[0-9a-f]+)\s+(.*?)\s*(\d+)x(\d+)\s+map=(\d+) or=(\d+)\s*(.*)$'),
    'sample': re.compile(r'\((\d+),(\d+)\)=(\w+)'),
}

METRICS = [
    ('xorg_cpu', 'Xorg CPU %'), ('xorg_sys', 'Xorg kernel %'), ('xorg_usr', 'Xorg user %'),
    ('wakeups', 'Xorg ctx sw/s'), ('churn', 'grant churn MB/s'), ('new_maps', 'new grant maps'),
    ('live_maps', 'live grant maps'), ('work_cpu', 'workload CPU %'), ('fps', 'fps'),
    ('dom0_xorg', 'dom0 Xorg %'), ('guid', 'qubes-guid %'),
]


def parse_ab(path):
    windows, cur = [], None
    for line in open(path, errors='replace'):
        line = line.rstrip('\n')
        m = RE['window'].match(line)
        if m:
            cur = {'mode': m[1], 'workload': m[2], 'variant': m[3], 'tag': m[4], 'start': m[5], 'problems': []}
            windows.append(cur)
            continue
        m = RE['failed'].match(line)
        if m:
            for w in windows:
                if w['tag'] == m[1]:
                    w['failed'] = True
            continue
        if cur is None:
            continue
        if (m := RE['driver'].match(line)):
            cur['driver_pid'], cur['loaded_sha256'], cur['driver_match'] = int(m[1]), m[2], m[4]
        elif (m := RE['abmeas'].match(line)):
            cur.update(ab_label=m[1], ab_dt=float(m[2]), ab_usr=float(m[3]), ab_sys=float(m[4]), wakeups=int(m[5]),
                       work_cpu=float(m[7]), new_maps=int(m[8]), churn=float(m[9]) if m[9] else 0.0,
                       live_maps=int(m[10]), live_pages=int(m[11]))
        elif (m := RE['xticks'].match(line)):
            tck, dt = int(m[2]), float(m[6]) - float(m[3])
            cur['xticks_pid'] = int(m[1])
            cur['xorg_usr'] = 100.0 * (int(m[7]) - int(m[4])) / tck / dt
            cur['xorg_sys'] = 100.0 * (int(m[8]) - int(m[5])) / tck / dt
            cur['xorg_cpu'] = cur['xorg_usr'] + cur['xorg_sys']
        elif (m := RE['work'].match(line)):
            if m[3].isdigit() and m[4].isdigit():
                cur['fps'] = (int(m[4]) - int(m[3])) / (float(m[6]) - float(m[5]))
        elif (m := RE['dom0'].match(line)):
            for part in m[2].split(' | '):
                p = RE['dom0part'].match(part)
                if p and p[1] == 'dom0-Xorg':
                    cur['dom0_xorg'] = float(p[2]) + float(p[3])
                elif p and p[1] == 'qubes-guid':
                    cur['guid'] = float(p[2]) + float(p[3])
        elif (m := RE['visible'].match(line)):
            c = re.search(r'colours=(\d+)', m[1])
            cur['visible'] = int(c[1]) if c else ('unchecked' if 'unchecked' in m[1] else 0)
        elif RE['end'].match(line):
            cur['ended'] = True
    return windows


def validate(w):
    p = w['problems']
    if w.get('failed'):
        p.append('window script failed')
    if w.get('driver_match') != 'yes':
        p.append('loaded driver not verified (match=%s)' % w.get('driver_match', 'missing'))
    if 'xorg_cpu' not in w or 'ab_dt' not in w:
        p.append('no measurement')
    elif w.get('driver_pid') != w.get('xticks_pid'):
        p.append('measured Xorg pid %s is not the verified one %s' % (w.get('xticks_pid'), w.get('driver_pid')))
    if w['workload'] in ('gtkimg', 'browser') and 'fps' not in w:
        p.append('no frame counter')
    if w['mode'] == 'e2e' and w['workload'] != 'idle':
        v = w.get('visible')
        if v != 'unchecked' and (v is None or v < MIN_VISIBLE_COLOURS):
            p.append('not visible in dom0 (%s colours)' % v)
    w['valid'] = not p
    return w


def stats(values):
    return {'n': len(values), 'mean': statistics.mean(values), 'min': min(values), 'max': max(values)} if values else None


def fmt(s, digits=2):
    if not s:
        return '-'
    if s['n'] == 1:
        return '%.*f' % (digits, s['mean'])
    return '%.*f [%.*f-%.*f]' % (digits, s['mean'], digits, s['min'], digits, s['max'])


def separation(stock, patched):
    if not stock or not patched or stock['mean'] <= 0:
        return None, 'n/a'
    change = 100.0 * (patched['mean'] - stock['mean']) / stock['mean']
    if patched['max'] < stock['min'] and change <= -CPU_CHANGE:
        return change, 'LOWER (ranges do not overlap, %+.0f%%)' % change
    if patched['min'] > stock['max'] and change >= CPU_CHANGE:
        return change, 'HIGHER (ranges do not overlap, %+.0f%%)' % change
    return change, 'no clear difference (%+.0f%%, ranges overlap or change < %.0f%%)' % (change, CPU_CHANGE)


def verdicts(mode, wl, arms):
    s, p = arms.get('stock', {}), arms.get('patched', {})
    out = {}
    ns, np_ = (s.get('xorg_cpu') or {}).get('n', 0), (p.get('xorg_cpu') or {}).get('n', 0)
    out['runs'] = ('ok (%d+%d valid windows)' % (ns, np_)) if min(ns, np_) >= MIN_RUNS else \
        'INSUFFICIENT (%d stock, %d patched valid windows; need %d each)' % (ns, np_, MIN_RUNS)
    if wl in ('gtkimg', 'browser'):
        fs, fp = s.get('fps'), p.get('fps')
        if fs and fp and fs['mean'] > 0:
            d = (fp['mean'] - fs['mean']) / fs['mean']
            out['same_work'] = ('ok' if abs(d) <= FPS_REL else 'NOT SAME WORK') + \
                ' (fps %.1f vs %.1f, %+.1f%%)' % (fs['mean'], fp['mean'], 100 * d)
        else:
            out['same_work'] = 'NOT SAME WORK (no frame rate)'
    elif wl == 'term':
        ws, wp = s.get('work_cpu'), p.get('work_cpu')
        if ws and wp:
            d = abs(wp['mean'] - ws['mean'])
            ok = d <= max(WORK_CPU_REL * ws['mean'], WORK_CPU_ABS)
            out['same_work'] = ('ok' if ok else 'NOT SAME WORK') + \
                ' (terminal CPU %.2f%% vs %.2f%%)' % (ws['mean'], wp['mean'])
        else:
            out['same_work'] = 'NOT SAME WORK (no terminal CPU)'
    else:
        out['same_work'] = 'n/a (no client)'
    if wl in CHURN_WORKLOADS:
        sw, pw = arms.get('_stock_windows', []), arms.get('_patched_windows', [])
        stock_churns = bool(sw) and all(w['new_maps'] > 0 and w['churn'] > 0 for w in sw)
        patched_none = bool(pw) and all(w['new_maps'] == 0 for w in pw)
        if stock_churns and patched_none:
            out['mechanism'] = 'ok: stock allocates transient grants in every window, patched in none'
        elif not patched_none and pw:
            out['mechanism'] = 'FAIL: the patched driver still allocated transient grant mappings'
        else:
            out['mechanism'] = 'INCONCLUSIVE: the stock driver did not show grant churn in every window'
    else:
        out['mechanism'] = 'report only'
    out['xorg_cpu_change'], out['xorg_cpu'] = separation(s.get('xorg_cpu'), p.get('xorg_cpu'))
    out['xorg_sys_change'], out['xorg_sys'] = separation(s.get('xorg_sys'), p.get('xorg_sys'))
    if mode == 'e2e':
        parts = []
        for key, name in (('dom0_xorg', 'dom0 Xorg'), ('guid', 'qubes-guid')):
            _, txt = separation(s.get(key), p.get(key))
            parts.append('%s %s' % (name, txt))
        out['dom0'] = '; '.join(parts)
    return out


def parse_d0check(path):
    wins = []
    if not os.path.exists(path):
        return None, []
    visible = []
    for line in open(path, errors='replace'):
        m = RE['d0check'].match(line.strip())
        if m:
            samples = {(int(a), int(b)): c for a, b, c in RE['sample'].findall(m[7])}
            # the colour list is the last field and has spaces ("ff0000 x242,ffc1c1 x242")
            hist = re.search(r'colours:(.+)', m[7])
            wins.append({'id': m[1], 'name': m[2].strip(), 'w': int(m[3]), 'h': int(m[4]), 'or': int(m[6]),
                         'samples': samples, 'hist': hist[1] if hist else None})
        elif line.startswith('VISIBLE'):
            c = re.search(r'colours=(\d+)', line)
            visible.append(int(c[1]) if c else 0)
    return wins, visible


def wincheck(base):
    d = os.path.join(base, 'dom0', 'wincheck')
    res = {'checks': [], 'verdict': 'NOT RUN'}
    stock, sv = parse_d0check(os.path.join(d, 'd0check-stock.txt'))
    patched, pv = parse_d0check(os.path.join(d, 'd0check-patched.txt'))
    if stock is None or patched is None:
        return res
    ok = True

    def check(name, good, detail):
        nonlocal ok
        res['checks'].append(('PASS' if good else 'FAIL', name, detail))
        ok = ok and good

    def find(wins, key):
        return [w for w in wins if (w['w'], w['h'], w['or']) == key]

    for key, (name, expect) in STATIC_WINDOWS.items():
        ws, wp = find(stock, key), find(patched, key)
        if not wp:
            check(name, False, 'missing in dom0 with the patched driver')
            continue
        got = wp[0]['samples']
        same = bool(ws) and ws[0]['samples'] == got
        drawn = all(got.get(pt) == colour for pt, colour in expect.items())
        check(name, same and drawn, 'patched %s; stock %s' % (
            ' '.join('(%d,%d)=%s' % (x, y, c) for (x, y), c in sorted(got.items())),
            'identical' if same else ('different: %s' % (ws[0]['samples'] if ws else 'missing'))))
    small_s = [w for w in stock if w['hist'] and w['hist'].count(',') >= 1]
    small_p = [w for w in patched if w['hist'] and w['hist'].count(',') >= 1]
    if not small_s and not small_p:
        res['checks'].append(('INCONCLUSIVE', 'tray icon (GTK status icon)',
                              'no small dom0 window with two or more colours, with either driver'))
    else:
        same = sorted(w['hist'] for w in small_s) == sorted(w['hist'] for w in small_p)
        check('tray icon (GTK status icon)', bool(small_p) and same,
              'patched %s; stock %s' % ([w['hist'] for w in small_p], [w['hist'] for w in small_s]))
    if pv:
        check('dom0-resized terminal shows content', min(pv) >= MIN_VISIBLE_COLOURS,
              'distinct colours patched %s, stock %s' % (pv, sv))
    for v in ('stock', 'patched'):
        q = os.path.join(d, 'qstate-%s.txt' % v)
        if not os.path.exists(q):
            check('qube state (%s)' % v, False, 'qstate output missing')
            continue
        text = open(q, errors='replace').read()
        errs = [int(x) for x in re.findall(r'(?:no-grant|realized|alloc-fail|invalid-dim|failed-dump-lines)=(\d+)', text)]
        agent = re.search(r'agent: pid (\d+)', text)
        maps = re.search(r'granted mappings: (\d+), pages (\d+), by size \(pages:count\) (.*)', text)
        res['grants_' + v] = maps[0] if maps else None
        check('no window-dump errors, agent alive (%s)' % v, bool(errs) and not any(errs) and bool(agent),
              (maps[0] if maps else 'no grant summary') + '; error counters %s' % errs)
    res['verdict'] = 'PASS' if ok else 'FAIL'
    return res


def main():
    base = sys.argv[1]
    windows = []
    for mode in ('private', 'e2e'):
        for cand in (os.path.join(base, 'ab-%s.log' % mode), os.path.join(base, 'dom0', 'ab-%s.log' % mode)):
            if os.path.exists(cand):
                windows += [validate(w) for w in parse_ab(cand)]
                break
    shas = {}
    for w in windows:
        if w['valid']:
            shas.setdefault(w['variant'], set()).add(w['loaded_sha256'])
    consistent = all(len(v) == 1 for v in shas.values()) and \
        len(set().union(*shas.values())) == len(shas) if shas else False
    table, groups = {}, {}
    for w in windows:
        if w['valid']:
            groups.setdefault((w['mode'], w['workload']), {}).setdefault(w['variant'], []).append(w)
    order = {'idle': 0, 'term': 1, 'gtkimg': 2, 'browser': 3}
    for key in sorted(groups, key=lambda k: (k[0] != 'e2e', order.get(k[1], 9))):
        arms = {}
        for variant, ws in groups[key].items():
            arms[variant] = {m: stats([w[m] for w in ws if m in w]) for m, _ in METRICS}
            arms['_%s_windows' % variant] = ws
        table[key] = {'arms': arms, 'verdicts': verdicts(key[0], key[1], arms)}

    out = ['# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps', '',
           'Generated %s from `%s`. Values are mean [min-max] over valid windows; CPU is %% of one CPU from '
           'Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.' % (time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()), base), '']
    invalid = [w for w in windows if not w['valid']]
    out += ['## Run validity', '',
            '- Windows parsed: %d; valid: %d; invalid: %d.' % (len(windows), len(windows) - len(invalid), len(invalid))]
    out += ['- Invalid `%s`: %s.' % (w['tag'], '; '.join(w['problems'])) for w in invalid]
    out += ['- Loaded driver sha256 per variant: %s; one hash per variant and different variants: %s.' % (
        ', '.join('%s %s' % (k, ','.join(sorted(x[:16] for x in v))) for k, v in sorted(shas.items())) or 'none',
        'yes' if consistent else 'NO'), '']
    out += ['## A/B table', '',
            '| Mode | Workload | Variant | n | ' + ' | '.join(label for _, label in METRICS) + ' |',
            '|' + '---|' * (4 + len(METRICS))]
    for (mode, wl), t in table.items():
        for variant in ('stock', 'patched'):
            a = t['arms'].get(variant)
            if not a:
                continue
            n = (a['xorg_cpu'] or {}).get('n', 0)
            out.append('| %s | %s | %s | %d | ' % (mode, wl, variant, n) + ' | '.join(
                fmt(a[m], 1 if m in ('wakeups', 'new_maps', 'live_maps', 'fps') else 2) for m, _ in METRICS) + ' |')
    out += ['', '## Verdicts', '']
    for (mode, wl), t in table.items():
        v = t['verdicts']
        out.append('- **%s / %s**: runs %s; same work %s; grant churn %s; Xorg CPU %s; Xorg kernel time %s%s.' % (
            mode, wl, v['runs'], v['same_work'], v['mechanism'], v['xorg_cpu'], v['xorg_sys'],
            ('; ' + v['dom0']) if 'dom0' in v else ''))
    wc = wincheck(base)
    headline = table.get(('e2e', 'term'), {}).get('verdicts')
    out += ['', '## Headline (TEST-PLAN.md, section "Claim")', '']
    if not headline:
        out.append('- NO RESULT: the real-session terminal A/B (e2e / term) has no valid windows.')
    else:
        cpu_lower = headline['runs'].startswith('ok') and headline['same_work'].startswith('ok') and \
            headline['mechanism'].startswith('ok') and headline['xorg_cpu'].startswith('LOWER')
        churn_only = headline['runs'].startswith('ok') and headline['mechanism'].startswith('ok')
        # TEST-PLAN.md claim rule: the four A/B gates above and a passing window check
        if cpu_lower and wc['verdict'] == 'PASS':
            out.append('- SPEED-UP SHOWN: in the real GUI session on this machine, the patched driver used less qube '
                       'Xorg CPU for the terminal load (%+.0f%%), with the same work and no transient grants seen.'
                       % headline['xorg_cpu_change'])
        elif cpu_lower:
            out.append('- SPEED-UP NOT CLAIMED: the patched driver used less qube Xorg CPU for the terminal load '
                       '(%+.0f%%), with the same work and no transient grants seen, but the claim rule also needs a '
                       'passing window check and the window check is %s.' % (headline['xorg_cpu_change'], wc['verdict']))
        elif churn_only:
            out.append('- GRANT CHURN REMOVED, NO SPEED-UP SHOWN: the mechanism holds on real hardware, but the qube '
                       'Xorg CPU difference does not meet the rule (%s; same work: %s).'
                       % (headline['xorg_cpu'], headline['same_work']))
        else:
            out.append('- NOT SHOWN: %s' % '; '.join('%s %s' % kv for kv in headline.items() if not str(kv[1]).startswith('ok')))
    regressions = ['%s/%s Xorg CPU %s' % (k[0], k[1], t['verdicts']['xorg_cpu']) for k, t in table.items()
                   if t['verdicts']['xorg_cpu'].startswith('HIGHER')]
    regressions += ['%s/%s %s' % (k[0], k[1], t['verdicts']['dom0']) for k, t in table.items()
                    if 'HIGHER' in t['verdicts'].get('dom0', '')]
    regressions += ['%s/%s frame rate %s' % (k[0], k[1], t['verdicts']['same_work']) for k, t in table.items()
                    if t['verdicts']['same_work'].startswith('NOT SAME WORK') and k[1] in ('gtkimg', 'browser')]
    out.append('- Possible regressions: %s.' % ('; '.join(regressions) if regressions else 'none flagged'))
    out += ['', '## Functional check of window kinds (real session, dom0 pixels)', '', '- Verdict: **%s**' % wc['verdict']]
    out += ['- %s %s: %s' % c for c in wc['checks']]
    for v in ('stock', 'patched'):
        if wc.get('grants_' + v):
            out.append('- Qube grants with %s: %s' % (v, wc['grants_' + v]))
    restore = os.path.join(base, 'restore.txt')
    rtext = open(restore, errors='replace').read() if os.path.exists(restore) else ''
    out += ['', '## Restore', '', '- %s' % (next((line for line in rtext.splitlines() if line.startswith(('RESTORED', 'NOT-RESTORED'))), None)
                                           or 'NOT RUN: no RESTORED line in restore.txt')]
    print('\n'.join(out))
    dump = {'windows': windows, 'table': {'%s/%s' % k: {'arms': {v: a for v, a in t['arms'].items() if not v.startswith('_')},
                                                         'verdicts': t['verdicts']} for k, t in table.items()},
            'wincheck': wc}
    with open(os.path.join(base, 'results.json'), 'w') as f:
        json.dump(dump, f, indent=1, default=str)


if __name__ == '__main__':
    main()
