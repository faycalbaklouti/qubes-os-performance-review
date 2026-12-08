#!/usr/bin/env python3
# Per-process (comm field) Admin API call summary between PBMARK markers. usage: tsum2.py FILE [dest_filter]
import sys, re, collections
f = sys.argv[1]; flt = sys.argv[2] if len(sys.argv) > 2 else None
pc = re.compile(r'^\s*(.+?)-(\d+)\s+\[\d+\]\s+\S+\s+([\d.]+): pbdesk_sendto: .*buf="([^"]*)".*comm="([^"]*)"')
pm = re.compile(r'([\d.]+): tracing_mark_write: PBMARK (\S+)')
pe = re.compile(r'([\d.]+): sched_process_exec: filename=(\S+)')
bycomm = collections.Counter(); meth = collections.Counter(); marks = []; lvm = []; tt = collections.defaultdict(list)
for line in open(f):
    m = pm.search(line)
    if m: marks.append((m.group(2), float(m.group(1)))); continue
    m = pe.search(line)
    if m:
        if m.group(2).endswith('/lvm'): lvm.append(round(float(m.group(1)), 2))
        continue
    m = pc.match(line)
    if not m: continue
    _, tid, ts, buf, comm = m.groups()
    if comm.startswith(('qvm-', 'python3', 'sh', 'bash')) and comm not in ('qvm-start-daemo',): continue  # skip CLI tools (mine and other sessions')
    dest = buf.rsplit(' ', 1)[-1]
    if flt and dest != flt and 'admin.vm.List' not in buf and 'admin.pool' not in buf: continue
    method = buf.split('+', 1)[0]; arg = buf.split('+', 1)[1].split(' ', 1)[0]
    bycomm[comm] += 1; meth[(comm, method + ('+' + arg if arg else ''))] += 1; tt[comm].append(float(ts))
print('marks:', [(n, round(t, 2)) for n, t in marks])
print('lvm execs:', len(lvm), lvm[:30])
for c, n in bycomm.most_common():
    print(f'{n:5d} {c}  (t={min(tt[c]):.2f}..{max(tt[c]):.2f})')
for (c, mm), n in sorted(meth.items(), key=lambda kv: (kv[0][0], -kv[1])):
    print(f'      {n:4d} {c:16s} {mm}')
