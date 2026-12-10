#!/usr/bin/python3
"""usage: abline.py OUTFILE PAIR ARM LOAD TAG D0-BEFORE D0-AFTER Q-BEFORE Q-AFTER SENT

Joins one measurement window of ab.sh into one JSON line appended to OUTFILE and prints a one-line summary.
D0-* are counters.py outputs (files), Q-* the qube's 'agent.sh irq' line followed by the test window's state.json,
SENT the line the load printed.
"""
import json
import re
import sys


def qube_side(path):
    with open(path) as f:
        raw = f.read()
    m = re.search(r'AGENTIRQ pid=(\S*) comm=(\S*) sum=(\d+) irqs=(\S*)', raw)
    j = raw[raw.find('{'):raw.rfind('}') + 1] if '{' in raw else ''
    window = json.loads(j) if j else None
    return {'agent_irq': int(m.group(3)) if m else None, 'agent_pid': m.group(1) if m else None,
            'agent_irqs': m.group(4) if m else None, 'window': window}


def main():
    out, pair, arm, load, tag, d0b, d0a, qb, qa, sent = sys.argv[1:11]
    with open(d0b) as f:
        before = json.load(f)
    with open(d0a) as f:
        after = json.load(f)
    with open(sent) as f:
        sent_line = f.read().strip()
    fields = dict(kv.split('=', 1) for kv in sent_line.split() if '=' in kv)
    rec = {'pair': int(pair), 'arm': arm, 'load': load, 'tag': tag, 'sent_line': sent_line,
           'sent': int(fields.get('count', 0)), 'd0_before': before, 'd0_after': after,
           'q_before': qube_side(qb), 'q_after': qube_side(qa)}
    with open(out, 'a') as f:
        f.write(json.dumps(rec, sort_keys=True) + '\n')
    b, a = before.get('proc') or {}, after.get('proc') or {}
    qwb, qwa = rec['q_before']['window'] or {}, rec['q_after']['window'] or {}
    print('WINDOW pair=%s arm=%s load=%s sent=%d guid_evtchn_irqs=+%d guid_wakeups=+%s syscalls=+%s cpu_ticks=+%s '
          'agent_irqs=+%s window_motion=+%s window_keys=+%s alive=%s' % (
              pair, arm, load, rec['sent'], after['irq_sum'] - before['irq_sum'],
              a.get('main_vcs', 0) - b.get('main_vcs', 0) if a and b else 'na',
              a.get('syscr', 0) + a.get('syscw', 0) - b.get('syscr', 0) - b.get('syscw', 0) if a and b else 'na',
              a.get('utime', 0) + a.get('stime', 0) - b.get('utime', 0) - b.get('stime', 0) if a and b else 'na',
              (rec['q_after']['agent_irq'] or 0) - (rec['q_before']['agent_irq'] or 0),
              qwa.get('motion', 0) - qwb.get('motion', 0), qwa.get('keys', 0) - qwb.get('keys', 0),
              after.get('alive')))


if __name__ == '__main__':
    if len(sys.argv) != 11:
        sys.exit(__doc__)
    main()
