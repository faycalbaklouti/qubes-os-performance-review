#!/usr/bin/env python3
"""Per-round tables for the forkserver lane's RESULTS.md, from the kit's runs.jsonl and analyze.py's metrics.

Usage: extra-tables.py RESULTS_DIR/RUN_ID   (reads runs.jsonl there, imports ../../analysis/analyze.py)
"""
import importlib.util
import json
import os
import statistics
import sys

run_dir = sys.argv[1]
fork_dir = os.path.abspath(os.path.join(run_dir, '..', '..'))
spec = importlib.util.spec_from_file_location('analyze', os.path.join(fork_dir, 'analysis', 'analyze.py'))
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)
recs = an.load_records([os.path.join(run_dir, 'runs.jsonl')])
expected = an.expected_files(an.read_env(os.path.join(fork_dir, 'build', 'version.env')))
for r in recs:
    r['metrics'] = dict(r.get('dom0') or {})
    r['metrics'].update(an.guest_metrics(r))
    r['problems'] = an.problems(r, expected)


def f(x, d=3):
    return '-' if x is None else '%.*f' % (d, x)


def first(trace, name):
    t = an.trace_times(trace, name)
    return t[0] if t else None


def guest_extra(r):
    g = r.get('guest') or {}
    tr = g.get('trace') or []
    target = (g.get('journal') or {}).get('session_target')
    out = {}
    if target is None:
        return out
    m = r['metrics']
    wfs_end = first(tr, 'wfs-end')
    out['target_to_first_wfs_end_s'] = None if wfs_end is None else wfs_end - target
    return out


def describe(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return '-'
    return '%s (%s-%s, n=%d)' % (f(statistics.median(vals)), f(min(vals)), f(max(vals)), len(vals))


lines = []
head = {'appvm': ['app_s', 'qvmrun_s', 'start_s', 'total_s'], 'preload': ['first_use_s', 'refill_s', 'paused_s', 'unpause_after_req_s'],
        'cold': ['first_use_s']}
for scn in ('appvm', 'preload', 'cold'):
    rows = [r for r in recs if r.get('scenario') == scn]
    if not rows:
        continue
    lines += ['', '### %s: every run (A = stock, B = patched; times in s; dom0 clock)' % scn, '']
    cols = head[scn] + ['socket_after_target_s', 'probe_after_target_s', 'autostart_s']
    if scn == 'preload':
        cols += ['session_before_pause', 'forkserver_before_pause', 'pause_gap_s', 'autostart_running_at_probe']
    else:
        cols += ['autostart_running_at_probe']
    lines += ['| round | arm | ' + ' | '.join(cols) + ' | busy % | valid |', '|' + '---|' * (len(cols) + 4)]
    for r in sorted(rows, key=lambda r: (r['round'], r['arm'])):
        m = r['metrics']
        vals = []
        for c in cols:
            v = m.get(c)
            vals.append(('yes' if v else 'no') if isinstance(v, bool) else f(v))
        lines.append('| %d | %s | %s | %s | %s |' % (r['round'], r['arm'].upper(), ' | '.join(vals), f(r.get('host_busy_pct'), 1),
                                                       'yes' if not r['problems'] else 'NO: ' + '; '.join(r['problems'])))
    lines += ['', 'Guest timeline, median (min-max, n) of valid runs, seconds on the qube uptime clock:', '',
              '| step | A (stock) | B (patched) |', '|---|---|---|']
    valid = [r for r in rows if not r['problems']]
    for key, label in (('socket_after_target_s', 'session target -> fork server process started'),
                       ('target_to_first_wfs_end_s', 'session target -> first qubes.WaitForSession returned'),
                       ('probe_after_target_s', 'session target -> probe command runs'),
                       ('autostart_s', 'qubes-session-autostart run time')):
        va, vb = [], []
        for r in valid:
            v = r['metrics'].get(key)
            if v is None and key == 'target_to_first_wfs_end_s':
                v = guest_extra(r).get(key)
            (va if r['arm'] == 'a' else vb).append(v)
        lines.append('| %s | %s | %s |' % (label, describe(va), describe(vb)))
print('\n'.join(lines))
