#!/usr/bin/env python3
# Read-only per-thread wakeup/CPU profiler for selected processes (uses /proc only).
# Usage: threadprof.py SECONDS REGEX   (REGEX matched against comm + cmdline)
# Also reports per-second rates of /proc/interrupts lines that mention "evtchn:".
import os
import re
import sys
import time

HZ = os.sysconf('SC_CLK_TCK')


def snap(rx):
    d = {}
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            with open(f'/proc/{p}/cmdline', 'rb') as f:
                cmd = f.read().replace(b'\0', b' ').decode(errors='replace').strip()
            with open(f'/proc/{p}/comm') as f:
                comm = f.read().strip()
            if not rx.search(comm + ' ' + cmd):
                continue
            for tid in os.listdir(f'/proc/{p}/task'):
                with open(f'/proc/{p}/task/{tid}/stat') as f:
                    st = f.read()
                tcomm = st[st.index('(') + 1:st.rindex(')')]
                fields = st[st.rindex(')') + 2:].split()
                cpu = int(fields[11]) + int(fields[12])
                scr = scw = 0
                try:
                    with open(f'/proc/{p}/task/{tid}/io') as f:
                        for line in f:
                            if line.startswith('syscr:'):
                                scr = int(line.split()[1])
                            elif line.startswith('syscw:'):
                                scw = int(line.split()[1])
                except OSError:
                    pass
                sw = 0
                with open(f'/proc/{p}/task/{tid}/status') as f:
                    for line in f:
                        if 'ctxt_switches' in line:
                            sw += int(line.split()[1])
                d[(p, tid)] = (cpu, sw, tcomm, cmd[:70], scr, scw)
        except (OSError, ValueError, IndexError):
            pass
    return d


def irqs():
    d = {}
    with open('/proc/interrupts') as f:
        for line in f:
            if 'evtchn:' not in line:
                continue
            parts = line.split()
            key = parts[0].rstrip(':')
            n = 0
            for x in parts[1:]:
                if x.isdigit():
                    n += int(x)
                else:
                    break
            d[key] = (n, ' '.join(parts[-1:]))
    return d


def main():
    iv = float(sys.argv[1])
    rx = re.compile(sys.argv[2])
    s0, i0, t0 = snap(rx), irqs(), time.time()
    time.sleep(iv)
    s1, i1, t1 = snap(rx), irqs(), time.time()
    dt = t1 - t0
    print(f'# host={os.uname().nodename} interval={dt:.1f}s')
    print('#  wakeups/s  cpu_ms/s  rsysc/s  wsysc/s     pid     tid  thread            cmd')
    per_proc = {}
    for k, v in sorted(s1.items(), key=lambda kv: (kv[0][0], int(kv[0][1]))):
        if k not in s0:
            continue
        wk = (v[1] - s0[k][1]) / dt
        cpu = (v[0] - s0[k][0]) * 1000.0 / HZ / dt
        rs = (v[4] - s0[k][4]) / dt
        ws = (v[5] - s0[k][5]) / dt
        pp = per_proc.setdefault(k[0], [0.0, 0.0, v[3]])
        pp[0] += wk
        pp[1] += cpu
        if wk >= 0.05 or cpu > 0 or rs >= 0.05:
            print(f'  {wk:9.2f} {cpu:9.2f} {rs:8.1f} {ws:8.1f} {k[0]:>7} {k[1]:>7}  {v[2]:<16}  {v[3]}')
    print('# per-process totals: wakeups/s cpu_ms/s pid cmd')
    for p, (wk, cpu, cmd) in sorted(per_proc.items(), key=lambda kv: -kv[1][0]):
        print(f'  {wk:9.2f} {cpu:9.2f} {p:>7}  {cmd}')
    rows = []
    for k, (n, name) in i1.items():
        if k in i0:
            r = (n - i0[k][0]) / dt
            if r >= 0.05:
                rows.append((r, k, name))
    rows.sort(reverse=True)
    print('# evtchn irqs/s: ' + '; '.join(f'{k}={r:.1f} ({name})' for r, k, name in rows[:20]))


if __name__ == '__main__':
    main()
