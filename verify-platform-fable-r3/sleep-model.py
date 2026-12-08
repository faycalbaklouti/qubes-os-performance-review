#!/usr/bin/env python3
"""Verifier fable-r3: independent model of the blkback v3 idle sleep loop (model tier only).

Timer wheel: calc_wheel_index()/calc_index() of kernel/time/timer.c (v6.18.64), HZ=1000.
One ring, no requests after t=0.  Grants: a batch last used at t=0 and, optionally,
a second batch last used at t=gap.  The ring thread starts its loop at t=start.

v3 loop (blkback.c at tag blkback-idle-v3):
    purge if now >= next_lru (then next_lru = now + 100, pgnt_expires = oldest + T)
    sleep towards max(pgnt_expires, next_lru), at most 7/8 of what is left
stock loop: purge if now > next_lru; always sleep 100.
A purge that finds expired grants queues the unmap work; while that work is
pending the thread sleeps 100 (work_busy()); the model lets the work finish
within the same jiffy or `workdelay` jiffies later.
"""
import random
import sys

HZ = 1000
LVL_CLK_SHIFT, LVL_BITS, LVL_DEPTH = 3, 6, 9
LVL_SIZE = 1 << LVL_BITS


def lvl_start(n):
    return (LVL_SIZE - 1) << ((n - 1) * LVL_CLK_SHIFT)


CUTOFF = lvl_start(LVL_DEPTH)
WHEEL_MAX = CUTOFF - (1 << ((LVL_DEPTH - 1) * LVL_CLK_SHIFT))


def fire(now, timeout):
    """jiffy at which schedule_timeout(timeout), called at `now`, wakes the task."""
    expires = now + timeout
    delta = expires - now
    lvl = None
    for n in range(1, LVL_DEPTH):
        if delta < lvl_start(n):
            lvl = n - 1
            break
    if lvl is None:
        if delta >= CUTOFF:
            expires = now + WHEEL_MAX
        lvl = LVL_DEPTH - 1
    sh = lvl * LVL_CLK_SHIFT
    return ((expires >> sh) + 1) << sh


def wait(now, timeout):
    """wait_event_*_timeout with a false condition: re-arms until the timeout is used up."""
    end = now + timeout
    while True:
        t = fire(now, end - now)
        if t >= end:
            return t
        now = t          # woke early (wheel capacity limit): sleep the rest


def simulate(version, T, start, gap, workdelay, base=0):
    """Returns (unmap times per batch, wake-ups, purge times)."""
    last_used = [base] + ([base + gap] if gap else [])
    live = list(last_used)
    unmapped = {}
    now = start
    next_lru = start    # the thread has just handled the last request
    valid = False
    expires = 0
    work_done_at = -1
    wakeups = 0
    purges = []
    guard = 0
    while live:
        guard += 1
        assert guard < 200 or version == "stock", "busy loop"
        due = now >= next_lru if version == "v3" else now > next_lru
        if due:
            purges.append(now)
            valid = False
            if not now < work_done_at:          # !work_busy()
                exp = [lu for lu in live if now - lu >= T]
                live = [lu for lu in live if now - lu < T]
                for lu in exp:
                    unmapped[lu] = now
                if live:
                    expires = min(live) + T
                    valid = True
                if exp:
                    work_done_at = now + workdelay
            next_lru = now + 100
        if not live:
            break
        if version == "stock":
            sleep = 100
        elif now < work_done_at:
            sleep = 100
        elif not valid:
            sleep = 100
        else:
            target = max(expires, next_lru)
            if now >= target:
                sleep = 100
            else:
                left = target - now
                sleep = left - left // 8
                assert sleep >= 1
        now = wait(now, sleep)
        wakeups += 1
    return unmapped, wakeups, purges


def main():
    random.seed(20261208)
    total = 0
    for T_s in (1, 10, 60, 600, 86400):
        T = T_s * HZ
        worst = {"stock": 0, "v3": 0}
        wk = {"stock": [0, 0], "v3": [10**9, 0]}
        min_gap = {"stock": 10**9, "v3": 10**9}
        later_than_stock_bound = 0
        cases = 0
        bases = [0] + [random.randrange(0, 2**40) for _ in range(40 if T_s < 86400 else 300)]
        versions = ("stock", "v3") if T_s < 86400 else ("v3",)
        for base in bases:
            for phase in (0, 1, 2, 3, 5, 7, 8, 13, 50, 99, 100, 101, 104, 200):
                for gap in (0, 1, 5, 8, 50, 99, 100, 101, 250, 5000):
                    if gap >= T:
                        continue
                    for workdelay in (0, 3):
                        s = base + gap + phase
                        for v in versions:
                            unm, w, purges = simulate(v, T, s, gap, workdelay, base)
                            late = max(unm[lu] - (lu + T) for lu in unm)
                            worst[v] = max(worst[v], late)
                            wk[v][0] = min(wk[v][0], w)
                            wk[v][1] = max(wk[v][1], w)
                            for a, b in zip(purges, purges[1:]):
                                min_gap[v] = min(min_gap[v], b - a)
                        cases += 1
        # stock's bound: one scan period.  Steady-state period is 104 jiffies
        # (100 + wheel rounding), so the bound is 103; the first period after
        # an arbitrary phase can be up to 108.
        print(f"T={T_s:>6}s cases={cases:>6}: lateness after expiry (jiffies): "
              f"stock max {worst['stock']}, v3 max {worst['v3']}; "
              f"wake-ups v3 {wk['v3'][0]}-{wk['v3'][1]} (stock up to {wk['stock'][1]}); "
              f"min purge spacing: stock {min_gap['stock']}, v3 {min_gap['v3']}")
    # the "nothing can expire" sleep on 64-bit
    mjo = ((2**63 - 1) >> 1) - 1
    t = fire(0, mjo)
    print(f"64-bit MAX_JIFFY_OFFSET sleep: first timer fires after {t} jiffies = {t / HZ / 86400:.2f} days; "
          f"remaining timeout then {mjo - t} jiffies (> 0, so the wait goes back to sleep)")
    mjo32 = ((2**31 - 1) >> 1) - 1
    t = fire(0, mjo32)
    print(f"32-bit MAX_JIFFY_OFFSET = {mjo32} jiffies = {mjo32 / HZ / 86400:.2f} days; "
          f"timer fires after {t} jiffies, wait ends at {wait(0, mjo32)} (< 2^31 = {2**31})")


main()
