#!/usr/bin/python3
# Model (not a kernel test): Linux timer-wheel expiry rounding at HZ=1000
# (kernel/time/timer.c calc_wheel_index/calc_index: LVL_CLK_SHIFT=3,
# LVL_SIZE=64, a timer fires at its bucket time, never early) applied to
# schedule_timeout().  A grant is last used at jiffy L; the ring's first
# housekeeping scan after the I/O happens at L + u, u uniform in [0, 104) ms.
# When is the grant unmapped, relative to its expiry E = L + timeout?
#   stock: scans every msecs_to_jiffies(100) timeout until one is >= E
#   v1:    one timeout of E - now, then 100 ms scans if still early
#   v2:    sleep left - left/8 and re-evaluate until >= E, purge at once
#   v3:    like v2, but the target is max(E, next_lru) and a purge (which
#          sets next_lru = now + 100) runs only when now >= next_lru
import random

def lvl_start(n):
    return (64 - 1) << ((n - 1) * 3)

def fire(now, timeout):
    expires = now + timeout
    lvl = 0
    while lvl < 8 and timeout >= lvl_start(lvl + 1):
        lvl += 1
    return ((expires >> (3 * lvl)) + 1) << (3 * lvl)

def stock(t, E):
    while t < E:
        t = fire(t, 100)
    return t, None

def v1(t, E):
    w = 0
    if t < E:
        t = fire(t, E - t); w += 1
    while t < E:
        t = fire(t, 100); w += 1
    return t, w

def v2(t, E):
    w = 0
    while t < E:
        left = E - t
        t = fire(t, left - left // 8); w += 1
    return t, w

def v3(t, E):
    next_lru = t + 100          # the scan at t ran and found nothing expired
    w = 0
    while True:
        target = max(E, next_lru)
        if t >= target:
            t = fire(t, 100)    # xen_blkif_sleep_time() falls back to LRU_INTERVAL
        else:
            left = target - t
            t = fire(t, left - left // 8)
        w += 1
        if t >= next_lru:       # purge allowed: scan
            if t >= E:
                return t, w
            next_lru = t + 100

random.seed(1)
for timeout_s in (10, 60, 600):
    res = {'stock': [], 'v1': [], 'v2': [], 'v3': []}
    nw2, nw3 = [], []
    for _ in range(50000):
        L = random.randrange(1 << 30)
        E = L + timeout_s * 1000
        scan = L + random.randrange(104)
        res['stock'].append(stock(scan, E)[0] - E)
        res['v1'].append(v1(scan, E)[0] - E)
        t, w = v2(scan, E); res['v2'].append(t - E); nw2.append(w)
        t, w = v3(scan, E); res['v3'].append(t - E); nw3.append(w)
    print('timeout %4ds: unmap time after expiry (ms): %s; wake-ups per expiry v2 %d-%d mean %.2f, v3 %d-%d mean %.2f' % (
        timeout_s,
        '; '.join('%s max %d mean %.1f' % (k, max(v), sum(v) / len(v)) for k, v in res.items()),
        min(nw2), max(nw2), sum(nw2) / len(nw2), min(nw3), max(nw3), sum(nw3) / len(nw3)))
