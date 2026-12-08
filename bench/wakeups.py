#!/usr/bin/env python3
# Sample per-process CPU time and context switches over an interval (non-invasive, /proc only).
import os, sys, time
def snap():
    d = {}
    hz = os.sysconf('SC_CLK_TCK')
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            with open(f'/proc/{p}/stat') as f:
                st = f.read()
            comm = st[st.index('(')+1:st.rindex(')')]
            fields = st[st.rindex(')')+2:].split()
            ut, stt = int(fields[11]), int(fields[12])
            vol = nvol = 0
            for tid in os.listdir(f'/proc/{p}/task'):
                with open(f'/proc/{p}/task/{tid}/status') as f:
                    for line in f:
                        if line.startswith('voluntary_ctxt_switches'):
                            vol += int(line.split()[1])
                        elif line.startswith('nonvoluntary_ctxt_switches'):
                            nvol += int(line.split()[1])
            with open(f'/proc/{p}/cmdline', 'rb') as f:
                cmd = f.read().replace(b'\0', b' ').decode(errors='replace').strip()[:90]
            d[p] = ((ut + stt) / hz, vol, nvol, comm, cmd or f'[{comm}]')
        except (OSError, ValueError, IndexError):
            pass
    return d
iv = float(sys.argv[1]) if len(sys.argv) > 1 else 30
a = snap(); t0 = time.time(); time.sleep(iv); b = snap(); dt = time.time() - t0
rows = []
for p, v in b.items():
    if p in a:
        cpu = (v[0] - a[p][0]) / dt * 100
        wk = (v[1] - a[p][1] + v[2] - a[p][2]) / dt
        if cpu > 0.05 or wk > 0.5:
            rows.append((wk, cpu, p, v[4]))
rows.sort(reverse=True)
print(f'interval {dt:.1f}s   wakeups/s  cpu%   pid  cmd')
for wk, cpu, p, cmd in rows[:40]:
    print(f'{wk:10.1f} {cpu:6.2f} {p:>7}  {cmd}')
