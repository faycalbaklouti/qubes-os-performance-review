#!/usr/bin/python3
"""usage: analyze.py RESULTS-DIR      (writes a RESULTS-draft in Markdown to stdout)

RESULTS-DIR is guid-ab.sh's results directory; this reads RESULTS-DIR/dom0/: ab/ab.jsonl, ab/launch-*.env,
func/func.txt, func/launch-*.env, guid logs (ab/guid-*.log, func/guid-*.log), capture/stock-capture.txt,
screensaver/state-*.txt and restore/. Counts are per measurement window; spreads are min-max over the pairs.
"""
import collections
import glob
import json
import os
import re
import statistics
import sys

LOADS = ['idle', 'motion', 'motionfast', 'keys', 'term']
ARMS = ['stock', 'patched']


def read(path):
    try:
        with open(path, errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def env(path):
    out = {}
    for line in read(path).splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            out[k] = v.strip('"')
    return out


def metrics(rec):
    b, a = rec['d0_before'], rec['d0_after']
    m = {'sent': rec['sent'], 'irq': a['irq_sum'] - b['irq_sum']}
    seen = re.search(r'arm_seen=(\S+)', rec.get('sent_line', ''))
    m['arm_ok'] = bool(seen) and seen.group(1) == rec['arm']
    m['alive'] = bool(a.get('alive'))
    pb, pa = b.get('proc'), a.get('proc')
    if pb and pa:
        tck = a.get('tck', 100)
        m['wake'] = pa['main_vcs'] - pb['main_vcs']
        m['wake_all'] = pa['vcs'] - pb['vcs']
        m['sys'] = pa['syscr'] + pa['syscw'] - pb['syscr'] - pb['syscw']
        m['cpu_ms'] = (pa['utime'] + pa['stime'] - pb['utime'] - pb['stime']) * 1000.0 / tck
        m['run_ms'] = (pa['run_ns'] - pb['run_ns']) / 1e6
    qb, qa = rec['q_before'], rec['q_after']
    if qb.get('agent_irq') is not None and qa.get('agent_irq') is not None and qb.get('agent_pid') == qa.get('agent_pid'):
        m['agent_irq'] = qa['agent_irq'] - qb['agent_irq']
    wb, wa = qb.get('window') or {}, qa.get('window') or {}
    m['recv'] = (wa.get('motion', 0) - wb.get('motion', 0)) if rec['load'].startswith('motion') else \
        (wa.get('keys', 0) - wb.get('keys', 0)) if rec['load'] == 'keys' else None
    if rec['sent']:
        for k in ('irq', 'wake', 'sys', 'agent_irq'):
            if m.get(k) is not None:
                m[k + '_per'] = m[k] / rec['sent']
    return m


def spread(values, fmt='%.0f'):
    values = [v for v in values if v is not None]
    if not values:
        return 'n/a'
    if len(values) == 1:
        return fmt % values[0]
    return (fmt + '-' + fmt + ' (median ' + fmt + ')') % (min(values), max(values), statistics.median(values))


def compare(stock, patched, what):
    s, p = [v for v in stock if v is not None], [v for v in patched if v is not None]
    if not s or not p:
        return 'n/a'
    ms, mp = statistics.median(s), statistics.median(p)
    change = '%+.0f%%' % (100.0 * (mp - ms) / ms) if ms else ('%+g' % (mp - ms))
    if max(p) < min(s):
        return '%s lower with the patch (ranges do not overlap, median %s)' % (what, change)
    if min(p) > max(s):
        return '%s higher with the patch (ranges do not overlap, median %s)' % (what, change)
    return '%s: no clear difference (ranges overlap, median %s)' % (what, change)


def log_lines(paths):
    norm = collections.Counter()
    for p in paths:
        for line in read(p).splitlines():
            line = re.sub(r'0x[0-9a-fA-F]+', 'HEX', line)
            line = re.sub(r'\d+', 'N', line).strip()
            if line:
                norm[line] += 1
    return norm


def main():
    root = os.path.join(sys.argv[1], 'dom0')
    out = []
    w = out.append
    w('# qubes-guid vchan change on bare metal: draft results (analyze.py)')
    w('')
    pre = read(os.path.join(root, 'preflight.txt'))
    for key in ('GUID MATCH', 'GUID MISMATCH', 'PKG qubes-gui-daemon', 'PKG xen-hypervisor', 'KERNEL', 'SELINUX'):
        for line in pre.splitlines():
            if line.startswith(key):
                w('- %s' % line)
    for name in ('state-after-off.txt', 'state-after-restore.txt'):
        st = read(os.path.join(root, 'screensaver', name))
        m = re.search(r'ROOTCOLOURS distinct=(\d+)', st)
        q = re.search(r'query: (.*)', st)
        w('- screen saver %s: %s; root grab %s colours' % (name.split('.')[0], q.group(1).strip() if q else 'n/a',
                                                            m.group(1) if m else 'n/a'))
    w('')

    w('## Launch fidelity (each launch against the stock daemon that capture.sh recorded)')
    w('')
    w('| Launch | Arm | argv | -C config | environment | credentials | namespace bind | binds in dom0 namespace | cgroup moved |')
    w('|---|---|---|---|---|---|---|---|---|')
    launches = sorted(glob.glob(os.path.join(root, '*', 'launch-*.env')))
    fidelity_ok = bool(launches)
    for path in launches:
        e = env(path)
        ok = all(e.get(k) == 'MATCH' for k in ('ARGV_CHECK', 'CONF_CHECK', 'ENV_CHECK', 'CREDS_CHECK')) \
            and e.get('ROOT_NS_BINDS') == '0' and e.get('ARM_SEEN') == e.get('ARM')
        fidelity_ok &= ok
        w('| %s | %s | %s | %s | %s | %s | %s | %s | %s |' % (
            os.path.basename(path)[7:-4], e.get('ARM'), e.get('ARGV_CHECK'), e.get('CONF_CHECK'), e.get('ENV_CHECK'),
            e.get('CREDS_CHECK'), 'yes' if e.get('NS_BIND') else 'NO', e.get('ROOT_NS_BINDS'), e.get('CGROUP_MOVED')))
    w('')

    recs = [json.loads(line) for line in read(os.path.join(root, 'ab', 'ab.jsonl')).splitlines() if line.strip()]
    by = collections.defaultdict(list)
    invalid = []
    for r in recs:
        m = metrics(r)
        if m['arm_ok'] and m['alive']:
            by[(r['load'], r['arm'])].append(m)
        else:
            invalid.append('%s pair %s %s (arm_ok=%s alive=%s)' % (r['load'], r['pair'], r['arm'], m['arm_ok'], m['alive']))
    w('## Counts per measurement window (min-max over pairs)')
    w('')
    w('IRQs = dom0 interrupts on the event channel of this qube\'s qubes-guid (one per notification the GUI agent '
      'sends dom0). Wakeups = voluntary context switches of the qubes-guid main thread. Agent IRQs = notifications '
      'dom0 sent the agent. Per-event values divide by the input events dom0 sent.')
    w('')
    w('| Load | Arm | Windows | IRQs | IRQs/event | Wakeups | Wakeups/event | Syscalls/event | CPU ms | Agent IRQs | Received/sent |')
    w('|---|---|---|---|---|---|---|---|---|---|---|')
    verdicts = {}
    for load in LOADS:
        for arm in ARMS:
            ms = by.get((load, arm), [])
            if not ms:
                continue
            recv = [m['recv'] for m in ms if m['recv'] is not None]
            sent = [m['sent'] for m in ms if m['sent']]
            w('| %s | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s |' % (
                load, arm, len(ms), spread([m['irq'] for m in ms]), spread([m.get('irq_per') for m in ms], '%.3f'),
                spread([m.get('wake') for m in ms]), spread([m.get('wake_per') for m in ms], '%.3f'),
                spread([m.get('sys_per') for m in ms], '%.2f'), spread([m.get('cpu_ms') for m in ms]),
                spread([m.get('agent_irq') for m in ms]),
                '%d/%d' % (sum(recv), sum(sent)) if recv and sent else 'n/a'))
        s, p = by.get((load, 'stock'), []), by.get((load, 'patched'), [])
        if s and p:
            verdicts[load] = (compare([m['irq'] for m in s], [m['irq'] for m in p], 'IRQs'),
                              compare([m.get('wake') for m in s], [m.get('wake') for m in p], 'wakeups'))
    w('')
    for load, (vi, vw) in verdicts.items():
        w('- %s: %s; %s' % (load, vi, vw))
    if invalid:
        w('- windows left out (arm changed or qubes-guid gone): %s' % '; '.join(invalid))
    w('')

    func = read(os.path.join(root, 'func', 'func.txt'))
    rows = collections.OrderedDict()
    for line in func.splitlines():
        m = re.match(r'FUNC check=(\S+) arm=(\S+) result=(\S+) ?(.*)', line)
        if m:
            rows.setdefault(m.group(1), {})[m.group(2)] = (m.group(3), m.group(4))
    w('## Functional checks')
    w('')
    w('| Check | stock | patched |')
    w('|---|---|---|')
    for check, arms in rows.items():
        cells = []
        for arm in ARMS:
            r, d = arms.get(arm, ('not run', ''))
            cells.append('%s: %s' % (r, d[:160].replace('|', '/')) if d else r)
        w('| %s | %s | %s |' % (check, cells[0], cells[1]))
    w('')
    eof = {arm: collections.Counter() for arm in ARMS}
    for check, arms in rows.items():
        if check.startswith('agent-restart-flood'):
            for arm, (_r, d) in arms.items():
                eof.setdefault(arm, collections.Counter())[d.split()[0] if d else 'unknown'] += 1
    w('- agent restarted under a pointer flood: %s' % '; '.join(
        '%s %s' % (arm, dict(c)) for arm, c in eof.items() if c))
    w('')

    w('## guid log lines that appear in only one arm (numbers and hex masked)')
    w('')
    logs = {arm: log_lines(p for p in glob.glob(os.path.join(root, '*', 'guid-*%s*.log' % arm)) if 'before-launch' not in p)
            for arm in ARMS}
    for arm, other in (('stock', 'patched'), ('patched', 'stock')):
        only = [l for l in logs[arm] if l not in logs[other]]
        w('- only %s (%d kinds): %s' % (arm, len(only), ' / '.join('`%s` x%d' % (l[:100], logs[arm][l]) for l in only[:12]) or 'none'))
    w('')

    w('## Verdict')
    w('')
    motion = by.get(('motion', 'stock')), by.get(('motion', 'patched'))
    reasons = []
    if not fidelity_ok:
        reasons.append('a launch did not match the stock daemon (argv, config, environment, credentials or binds)')
    if invalid:
        reasons.append('%d window(s) lost their arm or daemon' % len(invalid))
    if not (motion[0] and motion[1]):
        reasons.append('no motion windows for both arms')
    else:
        s, p = [m['irq'] for m in motion[0]], [m['irq'] for m in motion[1]]
        if not max(p) < min(s):
            reasons.append('motion IRQ ranges overlap')
        rs = sum(m['recv'] or 0 for m in motion[0]), sum(m['recv'] or 0 for m in motion[1])
        if abs(rs[0] - rs[1]) > 0.01 * max(rs):
            reasons.append('the qube received different numbers of motion events (%d vs %d)' % rs)
    if reasons:
        w('CLAIM: fewer qubes-guid wakeups NOT CLAIMED: %s.' % '; '.join(reasons))
    else:
        w('CLAIM: with the patch, dom0 took fewer event-channel interrupts per pointer event on this host (ranges '
          'do not overlap); see the table for the size. Counts transfer to other machines, times do not.')
    print('\n'.join(out))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main()
