set -u
F=<lab-run>/forkserver
R=$F/results/20261210T165914Z
python3 - "$R" <<'PY'
import datetime, glob, json, math, os, statistics, sys
R = sys.argv[1]
T975 = 2.262157  # t(0.975, df=9)
T975_8 = 2.306004  # df=8

def meta(d):
    m = {}
    for line in open(os.path.join(d, 'meta.env')):
        k, s, v = line.rstrip('\n').partition('=')
        if s: m[k] = v
    return m

def jl(p):
    return [json.loads(l) for l in open(p) if l.strip()]

events = jl(os.path.join(R, 'events.jsonl'))
runs = {}
for d in sorted(glob.glob(os.path.join(R, 'raw', '*-*-*'))):
    scn, arm, rnd = os.path.basename(d).split('-')
    m = meta(d)
    w = [x for x in jl(os.path.join(d, 'xwatch.jsonl')) if x.get('event') == 'map']
    g = json.load(open(os.path.join(d, 'guest.json')))
    runs[(scn, arm, int(rnd))] = dict(m=m, win=w[0] if w else None, g=g, d=d)

def utc(t):
    return datetime.datetime.fromtimestamp(t, datetime.UTC).strftime('%H:%M:%S.%f')[:-3]

def stats(ds, label):
    n = len(ds); mean = statistics.mean(ds); sd = statistics.stdev(ds)
    t = T975 if n == 10 else (T975_8 if n == 9 else None)
    half = t * sd / math.sqrt(n)
    print('%-44s n=%d median %+.4f mean %+.4f sd %.4f 95%%CI %+.4f..%+.4f (half %.4f) min %+.4f max %+.4f B<A %d/%d' % (
        label, n, statistics.median(ds), mean, sd, mean - half, mean + half, half, min(ds), max(ds), sum(x < 0 for x in ds), n))

def first_use(k):
    r = runs[k]; m = r['m']
    start = float(m['t2']) if k[0] == 'appvm' else float(m['t_req'])
    return r['win']['t'] - start

print('== A. headline paired differences (dom0 clock, from meta.env + xwatch.jsonl)')
for scn in ('appvm', 'preload', 'cold'):
    ds = [first_use((scn, 'b', i)) - first_use((scn, 'a', i)) for i in range(1, 11)]
    stats(ds, scn + ' first window')
    if scn == 'preload':
        stats(ds[1:], 'preload first window, rounds 2-10')
    if scn == 'cold':
        print('   cold r6/r7 deltas', [round(x, 4) for x in ds])
    if scn == 'preload':
        print('   preload deltas', [round(x, 4) for x in ds])

def ev_for(vm):
    return [e for e in events if e.get('subject') == vm]

print('== B. preload pause/unpause from events.jsonl')
pre = {}
for arm in 'ab':
    for i in range(1, 11):
        r = runs[('preload', arm, i)]; t_req = float(r['m']['t_req']); vm = r['m']['win_vm']
        ev = ev_for(vm)
        p = [e['t'] for e in ev if e['event'] == 'domain-paused' and e['t'] <= t_req]
        u = [e['t'] for e in ev if e['event'] == 'domain-unpaused' and e['t'] >= t_req]
        pre[(arm, i)] = dict(pause=p[-1] if p else None, unpause=u[0] if u else None, t_req=t_req)
for arm in 'ab':
    ps = [pre[(arm, i)]['unpause'] - pre[(arm, i)]['pause'] for i in range(2, 11)]
    us = [pre[(arm, i)]['unpause'] - pre[(arm, i)]['t_req'] for i in range(1, 11)]
    print(arm, 'paused rounds 2-10 median %.6f min %.6f max %.6f -> %.2f (%.2f-%.2f)' % (statistics.median(ps), min(ps), max(ps), statistics.median(ps), min(ps), max(ps)),
          '| req->unpause median %.4f min %.4f max %.4f' % (statistics.median(us), min(us), max(us)))

def target(g):
    return (g.get('journal') or {}).get('session_target')

def tr(g, name):
    return sorted(e['up'] for e in g.get('trace') or [] if e['event'] == name or e['event'].startswith(name + ':'))

print('== C. AppVM guest: session ready -> first qubes.WaitForSession end')
v = {}
for arm in 'ab':
    for i in range(1, 11):
        g = runs[('appvm', arm, i)]['g']
        v[(arm, i)] = tr(g, 'wfs-end')[0] - target(g)
for arm in 'ab':
    xs = [v[(arm, i)] for i in range(1, 11)]
    print(arm, 'median %.4f min %.4f max %.4f' % (statistics.median(xs), min(xs), max(xs)))
stats([v[('b', i)] - v[('a', i)] for i in range(1, 11)], 'appvm wfs-end after target, B-A')
stats([(float(runs[('appvm','b',i)]['m']['t3']) - float(runs[('appvm','b',i)]['m']['t2'])) - (float(runs[('appvm','a',i)]['m']['t3']) - float(runs[('appvm','a',i)]['m']['t2'])) for i in range(1, 11)], 'appvm qvm-run returned, B-A (dom0)')

print('== D. preload: split request->window at session ready (unpause joins the clocks)')
def pause_gap(g):
    gaps = [x for x in ((g.get('journal') or {}).get('gaps') or []) if x['len'] >= 2.0]
    return max(gaps, key=lambda x: x['len']) if gaps else None
parts = {}
for arm in 'ab':
    for i in range(1, 11):
        r = runs[('preload', arm, i)]; g = r['g']; gp = pause_gap(g); p = pre[(arm, i)]
        before = (p['unpause'] - p['t_req']) + (target(g) - gp['end'])
        total = first_use(('preload', arm, i))
        parts[(arm, i)] = (before, total - before, total, target(g) - gp['end'])
for idx, label in ((0, 'request -> session ready'), (1, 'session ready -> window'), (3, 'guest: first line after pause -> session ready')):
    for arm in 'ab':
        xs = [parts[(arm, i)][idx] for i in range(1, 11)]
        print('  %s %s median %.4f min %.4f max %.4f' % (label, arm, statistics.median(xs), min(xs), max(xs)))
    stats([parts[('b', i)][idx] - parts[('a', i)][idx] for i in range(1, 11)], '  preload ' + label + ' B-A')
print('  round 1: before %+.4f after %+.4f total %+.4f' % tuple(parts[('b', 1)][j] - parts[('a', 1)][j] for j in (0, 1, 2)))
print('  share of mean total lean before session ready: %.3f of %.3f' % (
    statistics.mean(parts[('b', i)][0] - parts[('a', i)][0] for i in range(1, 11)),
    statistics.mean(parts[('b', i)][2] - parts[('a', i)][2] for i in range(1, 11))))

print('== D2. AppVM: split at session ready (qubes.WaitForSession start joins the clocks: dom0 t2 ~ guest wfs-start)')
ap = {}
for arm in 'ab':
    for i in range(1, 11):
        r = runs[('appvm', arm, i)]; g = r['g']
        ws = tr(g, 'wfs-start')[0]
        before = target(g) - ws
        total = first_use(('appvm', arm, i))
        ap[(arm, i)] = (before, total - before)
for idx, label in ((0, 'qvm-run -> session ready'), (1, 'session ready -> window')):
    for arm in 'ab':
        xs = [ap[(arm, i)][idx] for i in range(1, 11)]
        print('  %s %s median %.4f min %.4f max %.4f' % (label, arm, statistics.median(xs), min(xs), max(xs)))
    stats([ap[('b', i)][idx] - ap[('a', i)][idx] for i in range(1, 11)], '  appvm ' + label + ' B-A')

print('== E. fork-server child timings (disposable runs)')
cs, cp, cnt = [], [], 0
for k, r in runs.items():
    fs = r['g'].get('forkservers') or []
    pids = {f['pid'] for f in fs}
    srv = [f for f in fs if f['ppid'] not in pids]; ch = [f for f in fs if f['ppid'] in pids]
    if k[0] == 'appvm':
        assert len(srv) == 1 and not ch, k
        continue
    assert len(srv) == 1 and len(ch) == 1, k
    cnt += 1
    cs.append(ch[0]['start_up'] - srv[0]['start_up'])
    cp.append(tr(r['g'], 'probe-start')[0] - ch[0]['start_up'])
print('runs %d: child after server %.3f-%.3f s; probe after child %.3f-%.3f s' % (cnt, min(cs), max(cs), min(cp), max(cp)))

print('== F. mapped frame vs client window')
fr = sum(1 for r in runs.values() if r['win']['mapped'] != r['win']['window'])
print('mapped != window in %d/%d; override_redirect True in %d; titles %s' % (fr, len(runs), sum(bool(r['win'].get('override_redirect')) for r in runs.values()),
      sorted({r['win'].get('title') for r in runs.values()})))

print('== G. times (UTC)')
starts = sorted((float(r['m'].get('t0') or r['m'].get('t_req')), k) for k, r in runs.items())
wins = sorted((r['win']['t'], k) for k, r in runs.items())
print('first request', utc(starts[0][0]), starts[0][1], '| last request', utc(starts[-1][0]), starts[-1][1], '| last window', utc(wins[-1][0]), wins[-1][1])
mt = max(os.path.getmtime(p) for p in glob.glob(os.path.join(R, 'raw', '*', '*')))
print('latest raw file mtime', utc(mt))

print('== H. autostart run time, paired (guest)')
for scn in ('appvm', 'preload', 'cold'):
    a = {}
    for arm in 'ab':
        for i in range(1, 11):
            g = runs[(scn, arm, i)]['g']
            a[(arm, i)] = tr(g, 'autostart-end')[-1] - tr(g, 'autostart-start')[0]
    ds = [a[('b', i)] - a[('a', i)] for i in range(1, 11)]
    print('%s autostart B-A median %+.3f min %+.3f max %+.3f; B longer %d, tie %d; medians A %.3f B %.3f (diff %+.3f)' % (
        scn, statistics.median(ds), min(ds), max(ds), sum(x > 0.0005 for x in ds), sum(abs(x) <= 0.0005 for x in ds),
        statistics.median(a[('a', i)] for i in range(1, 11)), statistics.median(a[('b', i)] for i in range(1, 11)),
        statistics.median(a[('b', i)] for i in range(1, 11)) - statistics.median(a[('a', i)] for i in range(1, 11))))

print('== J. SigIgn of fork-server processes')
from collections import Counter
c = Counter()
for k, r in runs.items():
    fs = r['g'].get('forkservers') or []
    pids = {f['pid'] for f in fs}
    for f in fs:
        c[(k[1], 'child' if f['ppid'] in pids else 'server', f['sigign'])] += 1
for k2, n in sorted(c.items()):
    print(k2, n)
print('== app (probe) masks recorded anywhere?', any('sigign' in json.dumps(e) for r in runs.values() for e in (r['g'].get('trace') or [])))
PY
echo '== I. copies of runs.jsonl'
sha256sum $R/runs.jsonl $R/orig-runs.jsonl $F/results/results/20261210T165914Z/runs.jsonl
