#!/usr/bin/python3
"""Turn one raw perf2fork run directory into a single JSON line (the run record).

Usage: p2f-emit.py RAW_DIR [EVENTS_JSONL]
dom0-clock fields (t0, t1, t2, t3, t_req, t_win) are dom0 time.time() values;
the 'dom0' section holds the derived durations in seconds.
"""
import json
import os
import sys


def read_meta(raw):
    meta = {}
    with open(os.path.join(raw, 'meta.env')) as f:
        for line in f:
            key, sep, value = line.rstrip('\n').partition('=')
            if sep:
                meta[key] = value
    return meta


def load_json(raw, name):
    try:
        with open(os.path.join(raw, name)) as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as err:
        return {'_error': '%s: %s' % (name, err)}


def load_jsonl(path):
    records = []
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except ValueError:
                    records.append({'_unparsed': line[:200]})
    except OSError:
        pass
    return records


def num(meta, key):
    try:
        return float(meta[key])
    except (KeyError, ValueError):
        return None


def diff(a, b):
    return None if a is None or b is None else round(b - a, 6)


def main():
    raw = sys.argv[1]
    events_path = sys.argv[2] if len(sys.argv) > 2 else None
    meta = read_meta(raw)
    rec = {'schema': 'perf2fork-run/1'}
    for key in ('scenario', 'arm', 'run_id', 'host', 'vm', 'dvm', 'win_vm', 'status'):
        if key in meta:
            rec[key] = meta[key]
    rec['round'] = int(meta.get('round', 0))
    for key in ('t0', 't1', 't2', 't3', 't_req', 'idle_wait_s', 'host_busy_pct'):
        rec[key] = num(meta, key)
    rec['idle_timed_out'] = meta.get('idle_timed_out') == '1'
    watch = load_jsonl(os.path.join(raw, 'xwatch.jsonl'))
    hit = next((w for w in watch if w.get('event') == 'map'), None)
    rec['t_win'] = hit['t'] if hit else None
    rec['watch'] = watch

    d = {}
    if rec.get('scenario') == 'appvm':
        d['start_s'] = diff(rec['t0'], rec['t1'])
        d['qvmrun_s'] = diff(rec['t2'], rec['t3'])
        d['app_s'] = diff(rec['t2'], rec['t_win'])
        d['total_s'] = diff(rec['t0'], rec['t_win'])
    else:
        d['first_use_s'] = diff(rec['t_req'], rec['t_win'])
    if rec.get('scenario') == 'preload':
        before = load_json(raw, 'preload-before.json') or {}
        refill = load_json(raw, 'refill.json') or {}
        rec['preload_before'] = before
        rec['refill'] = refill
        d['used_preload'] = bool(rec.get('win_vm')) and rec.get('win_vm') in before.get('names', [])
        if refill.get('event') == 'preload-ready':
            d['refill_s'] = diff(rec['t_req'], refill.get('t'))
        if events_path and rec.get('win_vm') and rec['t_req'] is not None:
            mine = [e for e in load_jsonl(events_path) if e.get('subject') == rec['win_vm']]
            # qubesd also sends domain-unpaused when the preload is created, before it is
            # paused; the unpause that serves the request is the first one after t_req.
            paused = [e['t'] for e in mine if e.get('event') == 'domain-paused' and e['t'] <= rec['t_req']]
            unpaused = [e['t'] for e in mine if e.get('event') == 'domain-unpaused' and e['t'] >= rec['t_req']]
            if unpaused:
                d['unpause_after_req_s'] = diff(rec['t_req'], unpaused[0])
                if paused:
                    d['paused_s'] = diff(paused[-1], unpaused[0])
    rec['dom0'] = d
    rec['guest'] = load_json(raw, 'guest.json')
    print(json.dumps(rec, sort_keys=True))


if __name__ == '__main__':
    main()
