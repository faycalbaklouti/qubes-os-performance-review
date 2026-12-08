#!/usr/bin/python3
# pb-dom0mgmt: read-only per-thread wakeup + blocking-syscall sampler (reads /proc only)
# usage: threads.py SECONDS HZ PID [PID...]
import os, sys, time, struct, collections

SYSNAMES = {0: 'read', 1: 'write', 7: 'poll', 23: 'select', 35: 'nanosleep',
            202: 'futex', 230: 'clock_nanosleep', 232: 'epoll_wait',
            270: 'pselect6', 271: 'ppoll', 281: 'epoll_pwait', 441: 'epoll_pwait2',
            61: 'wait4', 45: 'recvfrom', 47: 'recvmsg', 43: 'accept', 288: 'accept4',
            44: 'sendto', 46: 'sendmsg', 3: 'close', 257: 'openat', 72: 'fcntl'}


def rd(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return None


def ctx(pid, tid):
    s = rd('/proc/%d/task/%d/status' % (pid, tid))
    if not s:
        return None
    v = n = 0
    for line in s.splitlines():
        if line.startswith('voluntary_ctxt_switches'):
            v = int(line.split()[1])
        elif line.startswith('nonvoluntary_ctxt_switches'):
            n = int(line.split()[1])
    return v, n


def stat_cpu(pid, tid):
    s = rd('/proc/%d/task/%d/stat' % (pid, tid))
    if not s:
        return 0
    f = s.rsplit(')', 1)[1].split()
    return int(f[11]) + int(f[12])


def readmem(pid, addr, size):
    try:
        with open('/proc/%d/mem' % pid, 'rb') as f:
            f.seek(addr)
            return f.read(size)
    except (OSError, ValueError, OverflowError):
        return None


def timeout_of(pid, nr, args):
    # returns timeout in ms (float) or None (infinite / unknown)
    try:
        if nr == 7:  # poll(fds, nfds, timeout)
            t = args[2] & 0xffffffff
            if t >= 0x80000000:
                t -= 0x100000000
            return None if t < 0 else float(t)
        if nr in (232, 281):  # epoll_wait(epfd, ev, max, timeout)
            t = args[3] & 0xffffffff
            if t >= 0x80000000:
                t -= 0x100000000
            return None if t < 0 else float(t)
        ptr = None
        if nr == 271:
            ptr = args[2]
        elif nr == 441:
            ptr = args[3]
        elif nr == 270:
            ptr = args[4]
        elif nr == 202:
            op = args[1] & 0x7f
            if op in (0, 9):  # WAIT, WAIT_BITSET
                ptr = args[3]
        elif nr == 230:
            ptr = args[2]
        elif nr == 35:
            ptr = args[0]
        if not ptr:
            return None
        b = readmem(pid, ptr, 16)
        if not b or len(b) < 16:
            return None
        sec, nsec = struct.unpack('qq', b)
        if nr == 202 and (args[1] & 0x7f) == 9:
            clk = time.CLOCK_REALTIME if args[1] & 256 else time.CLOCK_MONOTONIC
            return sec * 1000.0 + nsec / 1e6 - time.clock_gettime(clk) * 1000.0
        if nr == 230 and args[1] & 1:
            return sec * 1000.0 + nsec / 1e6 - time.clock_gettime(args[0]) * 1000.0
        return sec * 1000.0 + nsec / 1e6
    except Exception:
        return None


def fdname(pid, fd):
    try:
        return os.readlink('/proc/%d/fd/%d' % (pid, fd))
    except OSError:
        return '?'


def main():
    secs = float(sys.argv[1])
    hz = float(sys.argv[2])
    pids = [int(p) for p in sys.argv[3:]]
    tids = {}
    for pid in pids:
        try:
            tids[pid] = sorted(int(t) for t in os.listdir('/proc/%d/task' % pid))
        except OSError:
            tids[pid] = []
    c0 = {(p, t): ctx(p, t) for p in pids for t in tids[p]}
    u0 = {(p, t): stat_cpu(p, t) for p in pids for t in tids[p]}
    samples = collections.defaultdict(collections.Counter)
    tmo = collections.defaultdict(collections.Counter)
    pollfds = {}
    t_start = time.monotonic()
    nsamp = 0
    if hz > 0:
        while time.monotonic() - t_start < secs:
            for p in pids:
                for t in tids[p]:
                    s = rd('/proc/%d/task/%d/syscall' % (p, t))
                    if s is None:
                        continue
                    s = s.split()
                    if not s:
                        continue
                    if s[0] == 'running':
                        samples[(p, t)]['running'] += 1
                        continue
                    nr = int(s[0])
                    if nr < 0:
                        samples[(p, t)]['nr%d' % nr] += 1
                        continue
                    args = [int(x, 16) for x in s[1:7]]
                    name = SYSNAMES.get(nr, 'sys%d' % nr)
                    if nr in (0, 1, 45, 47, 43, 288):
                        name += '(%s)' % fdname(p, args[0])
                    samples[(p, t)][name] += 1
                    if nr in (7, 271) and (p, t) not in pollfds:
                        b = readmem(p, args[0], 8 * min(args[1], 64))
                        if b:
                            fl = []
                            for i in range(len(b) // 8):
                                fd, ev, rev = struct.unpack('ihh', b[8*i:8*i+8])
                                fl.append('%d:%s' % (fd, fdname(p, fd)))
                            pollfds[(p, t)] = fl
                    to = timeout_of(p, nr, args)
                    if to is not None:
                        key = to if isinstance(to, str) else round(to, -1 if to >= 100 else 0)
                        tmo[(p, t)][(name, key)] += 1
            nsamp += 1
            time.sleep(1.0 / hz)
    else:
        time.sleep(secs)
    el = time.monotonic() - t_start
    c1 = {(p, t): ctx(p, t) for p in pids for t in tids[p]}
    u1 = {(p, t): stat_cpu(p, t) for p in pids for t in tids[p]}
    tck = os.sysconf('SC_CLK_TCK')
    for p in pids:
        cmd = (rd('/proc/%d/cmdline' % p) or '').replace('\0', ' ')[:70]
        tot = 0.0
        lines = []
        for t in tids[p]:
            a, b = c0.get((p, t)), c1.get((p, t))
            if not a or not b:
                continue
            w = (b[0] - a[0] + b[1] - a[1]) / el
            tot += w
            cpu = (u1[(p, t)] - u0[(p, t)]) / tck / el * 100
            comm = (rd('/proc/%d/task/%d/comm' % (p, t)) or '?').strip()
            lines.append((w, '  tid %-8d %-16s wakeups/s=%6.2f cpu%%=%5.2f' % (t, comm, w, cpu), (p, t)))
        print('PID %d %s  total wakeups/s=%.2f (%.1fs, %d samples)' % (p, cmd, tot, el, nsamp))
        for w, l, k in sorted(lines, reverse=True):
            if w < 0.05 and not samples.get(k):
                continue
            print(l)
            if samples.get(k):
                tot_s = sum(samples[k].values())
                print('     syscalls: ' + ', '.join('%s=%.0f%%' % (n, 100.0 * c / tot_s) for n, c in samples[k].most_common(5)))
            if pollfds.get(k):
                print('     pollfds: ' + ' '.join(pollfds[k])[:400])
            if tmo.get(k):
                tot_t = sum(tmo[k].values())
                print('     timeouts(ms): ' + ', '.join('%s:%s=%.0f%%' % (n, v, 100.0 * c / tot_t) for (n, v), c in tmo[k].most_common(8)))


main()
