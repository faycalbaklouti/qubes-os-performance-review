#!/usr/bin/python3
# Model (not a kernel test) of the purge rate check in xen_blkif_schedule(),
# time_after_eq(jiffies, ring->next_lru), on a 32-bit kernel with HZ=1000.
#
# A ring runs its last purge at t0 (next_lru = t0 + LRU_INTERVAL) and then has
# no persistent grants, so xen_blkif_sleep_time() returns the "nothing can
# expire" sleep.  After an idle time D the frontend sends I/O again; from then
# on the thread runs its loop at least every LRU_INTERVAL (as stock does all
# the time).  How long after the I/O resumes does the first purge run?
#   stock:  no idle sleep, the loop runs every LRU_INTERVAL
#   v3-rc1: the idle sleep is MAX_SCHEDULE_TIMEOUT (the loop never runs)
#   v3:     the idle sleep is MAX_JIFFY_OFFSET; each timeout runs the loop,
#           including the purge check, which then refreshes next_lru
HZ = 1000
LRU = 100                                  # msecs_to_jiffies(LRU_INTERVAL)
BITS = 32
MOD = 1 << BITS
LONG_MAX = (1 << (BITS - 1)) - 1
MAX_JIFFY_OFFSET = (LONG_MAX >> 1) - 1     # include/linux/jiffies.h
INITIAL_JIFFIES = (-300 * HZ) % MOD        # include/linux/jiffies.h
DAY = 86400 * HZ


def time_after_eq(a, b):
    return ((a - b) % MOD) <= LONG_MAX     # (long)((a) - (b)) >= 0


def first_purge_delay(idle, cap):
    t0 = INITIAL_JIFFIES
    next_lru = (t0 + LRU) % MOD
    resume = t0 + idle
    if cap == 'stock':
        # the loop runs every LRU_INTERVAL and each run purges
        t = t0 + (idle // LRU) * LRU
        if t > t0:
            next_lru = (t + LRU) % MOD
    elif cap is not None:
        t = t0
        while t + cap <= resume:
            t += cap
            if time_after_eq(t % MOD, next_lru):
                next_lru = (t + LRU) % MOD
    # from the resume on, the loop runs every LRU_INTERVAL until a purge runs
    r = (resume - next_lru) % MOD
    if r <= LONG_MAX:
        return 0
    return -(-(MOD - r) // LRU) * LRU


steps = [d * DAY // 8 for d in range(0, 8 * 120 + 1)]       # every 3 h, 0-120 days
steps += [LONG_MAX - LRU + k for k in range(-2, 3)]         # around 24.86 days
for name, cap in (('stock', 'stock'), ('v3-rc1', None), ('v3', MAX_JIFFY_OFFSET)):
    res = [(first_purge_delay(d, cap), d) for d in steps]
    worst, at = max(res)
    late = sum(1 for r, _ in res if r > LRU)
    print('%-6s idle 0-120 days: first purge after the I/O resumes at most %.3f s later '
          '(worst at idle %.2f days); cases later than LRU_INTERVAL: %d of %d'
          % (name, worst / HZ, at / DAY, late, len(res)))
print('v3 idle wake-up interval on 32-bit, HZ=%d: MAX_JIFFY_OFFSET = %d jiffies = %.2f days'
      % (HZ, MAX_JIFFY_OFFSET, MAX_JIFFY_OFFSET / DAY))
