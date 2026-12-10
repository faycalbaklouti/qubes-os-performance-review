#!/usr/bin/env python3
"""Synthetic perf2fork runs with known effects, for dry-running the data path.

Writes raw run directories shaped like the ones p2f-round.sh writes, turns each
into a record with the real dom0/p2f-emit.py, and appends them to OUT_JSONL.
  --profile gain        R4.3-like: preload session starts after unpause; B is
                        ~0.45 s faster everywhere (expected: V1, V2, V3, V4, M1 PASS)
  --profile regression  main/4.4-like: session done before the pause; B's preload
                        first use is ~0.30 s slower (expected: V2 FAIL)
Three runs are deliberately broken (wrong files, no window, preload not used).
"""
import argparse
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
EMIT = os.path.join(HERE, '..', 'kit', 'dom0', 'p2f-emit.py')
STOCK = ('a' * 64, 'b' * 64)
PATCHED = ('c' * 64, 'd' * 64)


def guest(rng, arm, scenario, profile, t_boot_up):
    """Trace, journal and fork server data on the guest uptime clock."""
    trace, gaps = [], []
    paused_s = None
    if scenario == 'preload':
        wfrs_end = t_boot_up + 3.0
        trace += [{'real': 0, 'up': wfrs_end - 0.4, 'event': 'wfrs-start', 'pid': 500},
                  {'real': 0, 'up': wfrs_end, 'event': 'wfrs-end:0', 'pid': 500}]
        paused_s = rng.uniform(20, 40)
        if profile == 'gain':
            gap_start = wfrs_end + 0.02
            target = gap_start + paused_s + 1.2 + rng.gauss(0, 0.03)
        else:
            target = wfrs_end + 0.8 + rng.gauss(0, 0.03)
            gap_start = target + (0.03 if arm == 'b' else 0.55) + 0.25
        gap_end = gap_start + paused_s
        gaps.append({'len': paused_s, 'start': gap_start, 'end': gap_end})
    else:
        target = t_boot_up + 5.0 + rng.gauss(0, 0.05)
    fs = target + (0.03 + abs(rng.gauss(0, 0.01)) if arm == 'b' else 0.50 + rng.gauss(0, 0.03))
    as_start = target + (0.035 if arm == 'b' else 0.001)
    as_end = as_start + 0.65 + rng.gauss(0, 0.03)
    probe = fs + (0.25 if arm == 'b' else 0.20) + rng.gauss(0, 0.01)
    if scenario == 'preload' and profile == 'regression':
        probe = gap_end + 0.15
        if arm == 'b':
            as_end = gap_end + 0.55
        trace.append({'real': 0, 'up': fs + 0.25, 'event': 'wfs-end:0', 'pid': 600})
    trace += [{'real': 0, 'up': as_start, 'event': 'autostart-start', 'pid': 700},
              {'real': 0, 'up': as_end, 'event': 'autostart-end:0', 'pid': 700},
              {'real': 0, 'up': probe, 'event': 'probe-start', 'pid': 800}]
    files = PATCHED if arm == 'b' else STOCK
    return {
        'schema': 'perf2fork-guest/1', 'trace': trace,
        'forkservers': [{'pid': 900, 'ppid': 1, 'start_up': fs, 'sigign': '0000000000011000'}],
        'journal': {'session_target': target, 'gaps': gaps + [{'len': 0.4, 'start': 1.0, 'end': 1.4}]},
        'files': {'/usr/bin/qubes-session': files[0],
                  '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop': files[1]},
        'manifest': {'arm': arm, 'overlay': 'overlay'},
        'rpm': ['qubes-gui-agent-4.3.21-1.fc44.x86_64'],
    }, paused_s


def write_run(base, scenario, arm, rnd, profile, rng, clock, events):
    raw = os.path.join(base, 'raw', '%s-%s-%02d' % (scenario, arm, rnd))
    os.makedirs(raw)
    meta = {'scenario': scenario, 'arm': arm, 'round': rnd, 'run_id': 'synthetic-' + profile,
            'host': 'synthetic', 'idle_wait_s': 2.0, 'host_busy_pct': rng.uniform(1, 6), 'idle_timed_out': 0}
    g, paused_s = guest(rng, arm, scenario, profile, 0.0)
    b_gain = 0.45
    if scenario == 'appvm':
        t0 = clock
        t1 = t0 + 4.6 + rng.gauss(0, 0.06)
        t3 = t1 + 2.70 - (b_gain if arm == 'b' else 0) + rng.gauss(0, 0.06)
        t_win = t3 + 0.30 + rng.gauss(0, 0.03)
        meta.update(vm='p2f-app-' + arm, t0=t0, t1=t1, t2=t1, t3=t3, win_vm='p2f-app-' + arm)
        win_vm = meta['win_vm']
    else:
        t_req = clock
        if scenario == 'preload':
            base_s = 2.9 - (b_gain if arm == 'b' else 0) if profile == 'gain' else 2.2 + (0.30 if arm == 'b' else 0)
        else:
            base_s = 7.4 - (b_gain if arm == 'b' else 0)
        t_win = t_req + base_s + rng.gauss(0, 0.05)
        win_vm = 'disp%d' % (1000 + rnd * 2 + (arm == 'b'))
        meta.update(dvm='p2f-%s-%s' % ('dvm' if scenario == 'preload' else 'cold', arm), t_req=t_req, win_vm=win_vm)
        if scenario == 'preload':
            names = [win_vm]
            if rnd == 4 and arm == 'a':
                names = ['disp9999']
            with open(os.path.join(raw, 'preload-before.json'), 'w') as f:
                json.dump({'event': 'preload-ready', 't': t_req - 10, 'names': names, 'ready': names}, f)
            with open(os.path.join(raw, 'refill.json'), 'w') as f:
                json.dump({'event': 'preload-ready', 't': t_req + 9.5 + rng.gauss(0, 0.2), 'names': ['x']}, f)
            events.append({'t': t_req - paused_s + 0.05, 'subject': win_vm, 'event': 'domain-paused', 'kw': {}})
            events.append({'t': t_req + 0.05, 'subject': win_vm, 'event': 'domain-unpaused', 'kw': {}})
    if scenario == 'appvm' and arm == 'b' and rnd == 3:
        g['files']['/usr/bin/qubes-session'] = STOCK[0]
    with open(os.path.join(raw, 'meta.env'), 'w') as f:
        f.writelines('%s=%s\n' % kv for kv in meta.items())
    watch = [{'event': 'ready', 't': clock - 0.5}]
    if not (scenario == 'cold' and arm == 'a' and rnd == 5):
        watch.append({'event': 'map', 't': t_win, 'vm': win_vm, 'title': 'perf2fork-probe'})
    with open(os.path.join(raw, 'xwatch.jsonl'), 'w') as f:
        f.writelines(json.dumps(w) + '\n' for w in watch)
    with open(os.path.join(raw, 'guest.json'), 'w') as f:
        json.dump(g, f)
    return raw


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('out_jsonl')
    ap.add_argument('--profile', choices=('gain', 'regression'), default='gain')
    ap.add_argument('--rounds', type=int, default=10)
    ap.add_argument('--seed', type=int, default=20261210)
    ap.add_argument('--version-env', help='also write a matching version.env here')
    args = ap.parse_args()
    rng = random.Random(args.seed)
    clock = 1_800_000_000.0
    with tempfile.TemporaryDirectory(prefix='p2f-synth-') as base, open(args.out_jsonl, 'a') as out:
        events = []
        raws = []
        for scenario in ('appvm', 'preload', 'cold'):
            for rnd in range(1, args.rounds + 1):
                for arm in ('a', 'b'):
                    clock += 60
                    raws.append(write_run(base, scenario, arm, rnd, args.profile, rng, clock, events))
        events_path = os.path.join(base, 'events.jsonl')
        with open(events_path, 'w') as f:
            f.writelines(json.dumps(e) + '\n' for e in events)
        for raw in raws:
            out.write(subprocess.run([sys.executable, EMIT, raw, events_path], check=True,
                                     capture_output=True, text=True).stdout)
    if args.version_env:
        with open(args.version_env, 'w') as f:
            f.write('STOCK_QUBES_SESSION_SHA256="%s"\nSTOCK_DESKTOP_SHA256="%s"\n' % STOCK)
            f.write('PATCHED_QUBES_SESSION_SHA256="%s"\nPATCHED_DESKTOP_SHA256="%s"\n' % PATCHED)
    return 0


if __name__ == '__main__':
    sys.exit(main())
