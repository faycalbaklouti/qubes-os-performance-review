#!/usr/bin/env python3
# Non-invasive idle profile of a Linux qube or dom0, using /proc only.
# Usage: vmprofile.py [interval_seconds] [top_n]
import os
import sys
import time

HZ = os.sysconf('SC_CLK_TCK')


def procs():
    d = {}
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            with open(f'/proc/{p}/stat') as f:
                st = f.read()
            comm = st[st.index('(') + 1:st.rindex(')')]
            fields = st[st.rindex(')') + 2:].split()
            cpu = (int(fields[11]) + int(fields[12])) / HZ
            sw = 0
            for tid in os.listdir(f'/proc/{p}/task'):
                with open(f'/proc/{p}/task/{tid}/status') as f:
                    for line in f:
                        if line.endswith('ctxt_switches:\t0\n'):
                            continue
                        if 'ctxt_switches' in line:
                            sw += int(line.split()[1])
            wb = 0
            try:
                with open(f'/proc/{p}/io') as f:
                    for line in f:
                        if line.startswith('write_bytes:'):
                            wb = int(line.split()[1])
            except OSError:
                pass
            with open(f'/proc/{p}/cmdline', 'rb') as f:
                cmd = f.read().replace(b'\0', b' ').decode(errors='replace')
            d[p] = (cpu, sw, wb, (cmd.strip() or f'[{comm}]')[:100])
        except (OSError, ValueError, IndexError):
            pass
    return d


def interrupts():
    d = {}
    with open('/proc/interrupts') as f:
        ncpu = len(f.readline().split())
        for line in f:
            parts = line.split()
            if not parts:
                continue
            name = parts[0].rstrip(':')
            vals = []
            for x in parts[1:1 + ncpu]:
                if x.isdigit():
                    vals.append(int(x))
                else:
                    break
            desc = ' '.join(parts[1 + len(vals):])[:60]
            d[name] = (sum(vals), desc)
    return d


def softirqs():
    d = {}
    with open('/proc/softirqs') as f:
        f.readline()
        for line in f:
            parts = line.split()
            d[parts[0].rstrip(':')] = sum(int(x) for x in parts[1:])
    return d


def cpustat():
    with open('/proc/stat') as f:
        for line in f:
            if line.startswith('cpu '):
                return [int(x) for x in line.split()[1:]]
    return []


def diskstats():
    d = {}
    with open('/proc/diskstats') as f:
        for line in f:
            p = line.split()
            if p[2].startswith(('xvd', 'sd', 'nvme', 'vd', 'dm-', 'zram')):
                d[p[2]] = (int(p[3]), int(p[7]), int(p[9]))  # reads, writes, sectors written
    return d


def main():
    iv = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
    top = int(sys.argv[2]) if len(sys.argv) > 2 else 25
    p0, i0, s0, c0, d0 = procs(), interrupts(), softirqs(), cpustat(), diskstats()
    t0 = time.time()
    time.sleep(iv)
    p1, i1, s1, c1, d1 = procs(), interrupts(), softirqs(), cpustat(), diskstats()
    dt = time.time() - t0
    names = ['user', 'nice', 'system', 'idle', 'iowait', 'irq', 'softirq', 'steal']
    tot = sum(b - a for a, b in zip(c0, c1)) or 1
    print(f'# host={os.uname().nodename} interval={dt:.1f}s ncpu={os.cpu_count()}')
    print('# cpu split: ' + ' '.join(f'{n}={100.0 * (c1[k] - c0[k]) / tot:.2f}%'
                                     for k, n in enumerate(names) if k < len(c0)))
    rows = []
    for p, v in p1.items():
        if p in p0:
            cpu = (v[0] - p0[p][0]) / dt * 100
            wk = (v[1] - p0[p][1]) / dt
            wb = (v[2] - p0[p][2]) / dt / 1024
            if cpu > 0.04 or wk > 0.3 or wb > 0.5:
                rows.append((cpu, wk, wb, p, v[3]))
    rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
    print('# processes:   cpu%  wakeups/s  writeKiB/s   pid  cmd')
    for cpu, wk, wb, p, cmd in rows[:top]:
        print(f'  {cpu:12.2f} {wk:10.1f} {wb:11.1f} {p:>7}  {cmd}')
    irows = []
    for k, (v, desc) in i1.items():
        if k in i0:
            r = (v - i0[k][0]) / dt
            if r >= 0.5:
                irows.append((r, k, desc))
    irows.sort(reverse=True)
    print('# interrupts/s: ' + '; '.join(f'{k}={r:.1f} ({desc})' for r, k, desc in irows[:12]))
    print('# softirqs/s: ' + ' '.join(f'{k}={(s1[k] - s0.get(k, 0)) / dt:.1f}'
                                      for k in s1 if (s1[k] - s0.get(k, 0)) / dt >= 0.5))
    drows = []
    for k, v in d1.items():
        if k in d0:
            w = (v[1] - d0[k][1]) / dt
            ws = (v[2] - d0[k][2]) * 512 / 1024 / dt
            r = (v[0] - d0[k][0]) / dt
            if w > 0 or r > 0:
                drows.append(f'{k}: r/s={r:.2f} w/s={w:.2f} wKiB/s={ws:.1f}')
    print('# disk: ' + '; '.join(drows))


if __name__ == '__main__':
    main()
