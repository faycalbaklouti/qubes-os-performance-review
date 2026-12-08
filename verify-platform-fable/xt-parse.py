#!/usr/bin/python3
# Parse a xentrace binary (sched-min class only) and count vCPU wakeups
# (runstate blocked -> runnable) per domain; interval histogram for chosen domains.
# usage: xt-parse.py FILE SECONDS DOMID[,DOMID...]
import struct, sys, collections
data = open(sys.argv[1], 'rb').read()
secs = float(sys.argv[2])
want = [int(x) for x in sys.argv[3].split(',')] if len(sys.argv) > 3 else []
off = 0; n = len(data)
wake = collections.Counter(); last = {}; first_tsc = None; last_tsc = None
ivals = collections.defaultdict(list)
while off + 4 <= n:
    (h,) = struct.unpack_from('<I', data, off); off += 4
    ev = h & 0x0fffffff; nx = (h >> 28) & 7; has_tsc = h >> 31
    tsc = None
    if has_tsc:
        if off + 8 > n: break
        (tsc,) = struct.unpack_from('<Q', data, off); off += 8
    if off + 4 * nx > n: break
    ex = struct.unpack_from('<%dI' % nx, data, off); off += 4 * nx
    if ev == 0x0001f003:
        continue
    if (ev & 0x0ffff00f) == 0x00021001 and nx >= 1:
        prev = (ev >> 8) & 3; new = (ev >> 4) & 3
        dom = ex[0] >> 16; vcpu = ex[0] & 0xffff
        if tsc is not None:
            if first_tsc is None or tsc < first_tsc: first_tsc = tsc
            if last_tsc is None or tsc > last_tsc: last_tsc = tsc
        if prev == 2 and new == 1:
            wake[dom] += 1
            if dom in want and tsc is not None:
                k = (dom, vcpu)
                if k in last: ivals[dom].append(tsc - last[k])
                last[k] = tsc
span = (last_tsc - first_tsc) if first_tsc is not None else 0
hz = span / secs if secs else 0
print('records span %.0f TSC ticks over ~%.1f s (=> ~%.0f MHz)' % (span, secs, hz / 1e6))
for dom, c in sorted(wake.items()):
    print('dom %5d: %6d wakeups (blocked->runnable) = %7.1f /s' % (dom, c, c / secs))
for dom in want:
    v = sorted(ivals[dom])
    if not v or not hz: continue
    ms = [x * 1000.0 / hz for x in v]
    b = collections.Counter()
    for x in ms:
        b['<5' if x < 5 else '5-25' if x < 25 else '25-35' if x < 35 else '35-95' if x < 95 else '95-105' if x < 105 else '>105'] += 1
    print('dom %d inter-wakeup intervals (ms): median %.1f; buckets %s' % (dom, ms[len(ms) // 2], dict(b)))
