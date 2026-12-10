#!/usr/bin/env python3
"""A/B tables and verdicts for the perf2fork bare-metal measurement.

Usage: analyze.py [--version-env build/version.env] [--out REPORT.md]
                  [--csv runs.csv] [--summary-json summary.json] runs.jsonl [...]
Thresholds and their meaning are documented in TEST-PLAN.md.
"""
import argparse
import csv
import json
import shlex
import statistics
import sys

MIN_PAIRS = 8
GAIN_S = 0.20
GAIN_SHARE = 0.80
REGRESSION_S = 0.10
NO_REGRESSION_S = 0.05
START_EQUIV_S = 0.10
SOCKET_B_MAX_S = 0.10
SOCKET_B_SHARE = 0.90
SOCKET_A_MIN_S = 0.20
MIN_PAUSE_GAP_S = 2.0
SIGINT_SIGQUIT_BITS = 0x6

QS = '/usr/bin/qubes-session'
DT = '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop'

SCENARIO_TITLES = {
    'appvm': 'Fresh AppVM: qube start, then the first app (questions a and c)',
    'preload': 'Preloaded disposable: first use and refill (question b)',
    'cold': 'Disposable without preloading (first app in a fresh disposable)',
}
METRICS = {
    'appvm': [('app_s', 'qvm-run -> probe window (s)'),
              ('qvmrun_s', 'qvm-run returned (WaitForSession done) (s)'),
              ('start_s', 'qvm-start duration (s)'),
              ('total_s', 'qvm-start -> probe window (s)'),
              ('socket_after_target_s', 'guest: session target -> fork server (s)'),
              ('probe_after_target_s', 'guest: session target -> probe runs (s)'),
              ('autostart_end_after_probe_s', 'guest: probe runs -> autostart done (s)'),
              ('autostart_end_after_first_wfs_end_s', 'guest: first WaitForSession done -> autostart done (s)')],
    'preload': [('first_use_s', 'request -> probe window (s)'),
                ('refill_s', 'request -> new preload ready (s)'),
                ('socket_after_target_s', 'guest: session target -> fork server (s)'),
                ('probe_after_target_s', 'guest: session target -> probe runs (s)'),
                ('autostart_after_unpause_s', 'guest: unpause -> autostart done (s)'),
                ('autostart_end_after_probe_s', 'guest: probe runs -> autostart done (s)'),
                ('autostart_end_after_first_wfs_end_s', 'guest: first WaitForSession done -> autostart done (s)')],
    'cold': [('first_use_s', 'request -> probe window (s)'),
             ('socket_after_target_s', 'guest: session target -> fork server (s)'),
             ('probe_after_target_s', 'guest: session target -> probe runs (s)'),
             ('autostart_end_after_probe_s', 'guest: probe runs -> autostart done (s)'),
             ('autostart_end_after_first_wfs_end_s', 'guest: first WaitForSession done -> autostart done (s)')],
}


def load_records(paths):
    records = []
    for path in paths:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    return records


def read_env(path):
    env = {}
    if not path:
        return env
    with open(path) as f:
        for line in f:
            key, sep, value = line.strip().partition('=')
            if sep and not key.startswith('#'):
                parts = shlex.split(value)
                env[key] = parts[0] if parts else ''
    return env


def trace_times(trace, name):
    return sorted(e['up'] for e in trace if e['event'] == name or e['event'].startswith(name + ':'))


def pick_pause(gaps, paused_s):
    candidates = [g for g in gaps if g['len'] >= MIN_PAUSE_GAP_S]
    if not candidates:
        return None
    if paused_s is not None:
        return min(candidates, key=lambda g: abs(g['len'] - paused_s))
    return max(candidates, key=lambda g: g['len'])


def guest_metrics(rec):
    g = rec.get('guest')
    m = {}
    if not isinstance(g, dict) or 'trace' not in g:
        return m
    trace = g.get('trace') or []
    journal = g.get('journal') or {}
    target = journal.get('session_target')
    all_forkservers = g.get('forkservers') or []
    # The server forks one child per request; in a disposable the child serving the
    # still-running qubes.StartApp call is alive at collection time. Count servers only.
    server_pids = {f['pid'] for f in all_forkservers}
    forkservers = [f for f in all_forkservers if f['ppid'] not in server_pids]
    fs_start = min((f['start_up'] for f in forkservers), default=None)
    probes = trace_times(trace, 'probe-start')
    probe = probes[0] if probes else None
    as_starts = trace_times(trace, 'autostart-start')
    as_ends = trace_times(trace, 'autostart-end')
    as_end = as_ends[-1] if as_ends else None
    wfs_ends = trace_times(trace, 'wfs-end')
    pause = None
    if rec.get('scenario') == 'preload':
        pause = pick_pause(journal.get('gaps') or [], (rec.get('dom0') or {}).get('paused_s'))

    def span(a, b):
        if a is None or b is None:
            return None
        d = b - a
        if pause and a <= pause['start'] and pause['end'] <= b:
            d -= pause['len']
        return round(d, 6)

    m['forkserver_count'] = len(forkservers)
    m['forkserver_children'] = len(all_forkservers) - len(forkservers)
    m['sigint_or_sigquit_ignored'] = any(int(f['sigign'], 16) & SIGINT_SIGQUIT_BITS for f in all_forkservers)
    m['socket_after_target_s'] = span(target, fs_start)
    m['probe_after_target_s'] = span(target, probe)
    m['autostart_s'] = span(as_starts[0] if as_starts else None, as_end)
    m['autostart_end_after_probe_s'] = span(probe, as_end)
    m['autostart_running_at_probe'] = None if probe is None or as_end is None else as_end > probe
    m['autostart_end_after_first_wfs_end_s'] = span(wfs_ends[0] if wfs_ends else None, as_end)
    if pause:
        m['pause_gap_s'] = pause['len']
        m['session_before_pause'] = None if target is None else target < pause['start']
        m['forkserver_before_pause'] = None if fs_start is None else fs_start < pause['start']
        if as_end is not None:
            m['autostart_after_unpause_s'] = round(max(0.0, as_end - pause['end']), 6)
    return m


def expected_files(env):
    if not env.get('STOCK_QUBES_SESSION_SHA256'):
        return {}
    return {'a': (env['STOCK_QUBES_SESSION_SHA256'], env.get('STOCK_DESKTOP_SHA256')),
            'b': (env.get('PATCHED_QUBES_SESSION_SHA256'), env.get('PATCHED_DESKTOP_SHA256'))}


def problems(rec, expected):
    reasons = []
    if rec.get('t_win') is None:
        reasons.append('probe window not seen')
    g = rec.get('guest')
    if not isinstance(g, dict) or 'trace' not in g:
        reasons.append('no guest data')
    else:
        files = g.get('files') or {}
        manifest = g.get('manifest') or {}
        if manifest.get('arm') not in (None, rec.get('arm')):
            reasons.append('guest manifest says arm %s' % manifest.get('arm'))
        want = expected.get(rec.get('arm'))
        if want and manifest.get('overlay', 'overlay') == 'overlay' and (files.get(QS), files.get(DT)) != want:
            reasons.append('guest files do not match arm %s' % rec.get('arm'))
        if rec['metrics'].get('forkserver_count') != 1:
            reasons.append('%s fork servers' % rec['metrics'].get('forkserver_count'))
    if rec.get('scenario') == 'preload' and not (rec.get('dom0') or {}).get('used_preload'):
        reasons.append('a preloaded disposable was not used')
    return reasons


def describe(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {'n': len(values), 'median': statistics.median(values), 'min': min(values), 'max': max(values)}


def paired_deltas(rows, metric):
    by_round = {}
    for r in rows:
        by_round.setdefault(r['round'], {})[r['arm']] = r['metrics'].get(metric)
    return [v['b'] - v['a'] for _, v in sorted(by_round.items())
            if v.get('a') is not None and v.get('b') is not None]


def verdict_gain(deltas):
    n = len(deltas)
    if n < MIN_PAIRS:
        return 'INCONCLUSIVE', '%d valid pairs, need %d' % (n, MIN_PAIRS)
    med = statistics.median(deltas)
    faster = sum(d < 0 for d in deltas)
    detail = 'median delta %+.3f s, B faster in %d/%d pairs' % (med, faster, n)
    if med <= -GAIN_S and faster >= GAIN_SHARE * n:
        return 'PASS', detail
    if med >= 0 or faster <= n / 2:
        return 'FAIL', detail
    return 'INCONCLUSIVE', detail


def verdict_no_regression(deltas):
    n = len(deltas)
    if n < MIN_PAIRS:
        return 'INCONCLUSIVE', '%d valid pairs, need %d' % (n, MIN_PAIRS)
    med = statistics.median(deltas)
    slower = sum(d > 0 for d in deltas)
    faster = sum(d < 0 for d in deltas)
    detail = 'median delta %+.3f s, B slower in %d/%d pairs' % (med, slower, n)
    if med >= REGRESSION_S and slower >= GAIN_SHARE * n:
        return 'FAIL', 'regression: ' + detail
    if med <= -GAIN_S and faster >= GAIN_SHARE * n:
        return 'PASS', 'gain: ' + detail
    if med <= NO_REGRESSION_S:
        return 'PASS', 'no regression: ' + detail
    return 'INCONCLUSIVE', detail


def verdict_equivalent(deltas):
    n = len(deltas)
    if n < MIN_PAIRS:
        return 'INCONCLUSIVE', '%d valid pairs, need %d' % (n, MIN_PAIRS)
    med = statistics.median(deltas)
    detail = 'median delta %+.3f s over %d pairs' % (med, n)
    return ('PASS' if abs(med) <= START_EQUIV_S else 'DIFFERENT'), detail


def verdict_mechanism(rows):
    a = [r['metrics'].get('socket_after_target_s') for r in rows if r['arm'] == 'a']
    b = [r['metrics'].get('socket_after_target_s') for r in rows if r['arm'] == 'b']
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if not a or not b:
        return 'INCONCLUSIVE', 'missing guest timings (A %d, B %d runs)' % (len(a), len(b))
    a_med = statistics.median(a)
    b_ok = sum(x <= SOCKET_B_MAX_S for x in b)
    detail = 'A median %.3f s; B <= %.2f s in %d/%d runs' % (a_med, SOCKET_B_MAX_S, b_ok, len(b))
    if a_med >= SOCKET_A_MIN_S and b_ok >= SOCKET_B_SHARE * len(b):
        return 'PASS', detail
    return 'FAIL', detail


def fmt(x, digits=3):
    return '-' if x is None else ('%.*f' % (digits, x))


def table_rows(scenario, rows):
    out = []
    for metric, label in METRICS[scenario]:
        sa = describe([r['metrics'].get(metric) for r in rows if r['arm'] == 'a'])
        sb = describe([r['metrics'].get(metric) for r in rows if r['arm'] == 'b'])
        deltas = paired_deltas(rows, metric)
        sd = describe(deltas)
        if not (sa or sb):
            continue
        faster = sum(d < 0 for d in deltas)
        out.append({
            'metric': metric, 'label': label, 'a': sa, 'b': sb, 'delta': sd,
            'b_faster': '%d/%d' % (faster, len(deltas)) if deltas else '-',
        })
    return out


def render_table(trows):
    lines = ['| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |',
             '|---|---|---|---|---|---|---|---|---|---|---|']
    for t in trows:
        a, b, d = t['a'] or {}, t['b'] or {}, t['delta'] or {}
        lines.append('| %s | %s | %s | %s-%s | %s | %s | %s-%s | %s | %s | %s..%s | %s |' % (
            t['label'], a.get('n', 0), fmt(a.get('median')), fmt(a.get('min')), fmt(a.get('max')),
            b.get('n', 0), fmt(b.get('median')), fmt(b.get('min')), fmt(b.get('max')),
            d.get('n', 0), fmt(d.get('median')), fmt(d.get('min')), fmt(d.get('max')), t['b_faster']))
    return lines


def share(rows, key, arm):
    vals = [r['metrics'].get(key) for r in rows if r['arm'] == arm]
    vals = [v for v in vals if v is not None]
    return '%d/%d' % (sum(bool(v) for v in vals), len(vals)) if vals else '-'


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('jsonl', nargs='+')
    ap.add_argument('--version-env')
    ap.add_argument('--out')
    ap.add_argument('--csv')
    ap.add_argument('--summary-json')
    args = ap.parse_args()

    records = load_records(args.jsonl)
    expected = expected_files(read_env(args.version_env))
    for rec in records:
        rec['metrics'] = dict(rec.get('dom0') or {})
        rec['metrics'].update(guest_metrics(rec))
        rec['problems'] = problems(rec, expected)
    valid = [r for r in records if not r['problems']]
    by_scn = {s: [r for r in valid if r.get('scenario') == s] for s in SCENARIO_TITLES}

    verdicts = []
    if by_scn['appvm']:
        verdicts.append(('V1 fresh AppVM, first app sooner (app_s)', *verdict_gain(paired_deltas(by_scn['appvm'], 'app_s'))))
    if by_scn['preload']:
        verdicts.append(('V2 preloaded disposable, first use not slower (first_use_s)',
                         *verdict_no_regression(paired_deltas(by_scn['preload'], 'first_use_s'))))
    if by_scn['appvm']:
        verdicts.append(('V3 qube start unchanged (start_s)', *verdict_equivalent(paired_deltas(by_scn['appvm'], 'start_s'))))
    if by_scn['cold']:
        verdicts.append(('V4 fresh disposable, first app sooner (first_use_s)', *verdict_gain(paired_deltas(by_scn['cold'], 'first_use_s'))))
    mech_rows = by_scn['appvm'] + by_scn['cold']
    if mech_rows:
        verdicts.append(('M1 mechanism: fork server right after the session target only in B', *verdict_mechanism(mech_rows)))
    fs_bad = [r for r in valid if r['metrics'].get('sigint_or_sigquit_ignored')]
    verdicts.append(('M4 no fork server ignores SIGINT/SIGQUIT', 'PASS' if not fs_bad else 'FAIL',
                     '%d of %d valid runs affected' % (len(fs_bad), len(valid))))

    rpms = sorted({p for r in records if isinstance(r.get('guest'), dict) for p in r['guest'].get('rpm') or []})
    lines = ['# perf2fork A/B report', '',
             'Records: %d (valid %d, excluded %d). Run ids: %s. Hosts: %s.' % (
                 len(records), len(valid), len(records) - len(valid),
                 ', '.join(sorted({str(r.get('run_id')) for r in records})),
                 ', '.join(sorted({str(r.get('host')) for r in records}))),
             'Guest packages seen: %s.' % (', '.join(rpms) or 'none'), '',
             'A = stock template clone, B = patched template clone. Times in seconds. '
             '"B-A" is the per-round paired difference; negative means B was faster.', '',
             '## Verdicts', '', '| check | verdict | detail |', '|---|---|---|']
    lines += ['| %s | **%s** | %s |' % v for v in verdicts]
    summary = {'verdicts': [{'check': c, 'verdict': v, 'detail': d} for c, v, d in verdicts],
               'records': len(records), 'valid': len(valid), 'excluded': len(records) - len(valid),
               'scenarios': {}}
    for scenario, title in SCENARIO_TITLES.items():
        rows = by_scn[scenario]
        if not rows:
            continue
        trows = table_rows(scenario, rows)
        summary['scenarios'][scenario] = trows
        lines += ['', '## %s' % title, ''] + render_table(trows)
        busy = describe([r.get('host_busy_pct') for r in rows])
        idle_to = sum(bool(r.get('idle_timed_out')) for r in rows)
        lines += ['', 'Host busy before runs: median %s %%, max %s %%; idle wait timed out in %d runs.' % (
            fmt(busy and busy['median'], 1), fmt(busy and busy['max'], 1), idle_to)]
        if scenario == 'preload':
            lines += ['',
                      'Session target reached before the preload was paused: A %s, B %s runs. '
                      'Autostart still running when the probe started: A %s, B %s runs. '
                      'Preloads used: %d of %d runs.' % (
                          share(rows, 'session_before_pause', 'a'), share(rows, 'session_before_pause', 'b'),
                          share(rows, 'autostart_running_at_probe', 'a'), share(rows, 'autostart_running_at_probe', 'b'),
                          sum(bool((r.get('dom0') or {}).get('used_preload')) for r in rows), len(rows))]
            summary['preload_session_before_pause'] = {
                'a': share(rows, 'session_before_pause', 'a'), 'b': share(rows, 'session_before_pause', 'b')}
        elif scenario in ('appvm', 'cold'):
            lines += ['', 'Autostart still running when the probe started: A %s, B %s runs.' % (
                share(rows, 'autostart_running_at_probe', 'a'), share(rows, 'autostart_running_at_probe', 'b'))]
    excluded = [r for r in records if r['problems']]
    if excluded:
        lines += ['', '## Excluded runs', '', '| scenario | arm | round | reasons |', '|---|---|---|---|']
        lines += ['| %s | %s | %s | %s |' % (r.get('scenario'), r.get('arm'), r.get('round'), '; '.join(r['problems']))
                  for r in excluded]
    report = '\n'.join(lines) + '\n'
    if args.out:
        with open(args.out, 'w') as f:
            f.write(report)
    else:
        sys.stdout.write(report)
    if args.summary_json:
        with open(args.summary_json, 'w') as f:
            json.dump(summary, f, indent=1, sort_keys=True)
    if args.csv:
        keys = sorted({k for r in records for k in r['metrics']})
        with open(args.csv, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['run_id', 'scenario', 'arm', 'round', 'valid', 'problems'] + keys)
            for r in records:
                w.writerow([r.get('run_id'), r.get('scenario'), r.get('arm'), r.get('round'),
                            not r['problems'], '; '.join(r['problems'])] + [r['metrics'].get(k) for k in keys])
    return 0


if __name__ == '__main__':
    sys.exit(main())
