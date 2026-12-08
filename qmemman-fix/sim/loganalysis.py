# qmemman-fix: what the #11121 debug log says about balloon speed and qmemmand's time budget.
# Evidence tier: REAL-HW (upstream log, parsed only).
import collections
import statistics as st
import sys

from logparse import parse

MiB = 1 << 20
P = parse(sys.argv[1])
t0, t1 = P["t_init"], P["t_end"]
span = t1 - t0
print("window after start-up: %.1f s, %d meminfo events, %d mem-set calls, %d balance() snapshots" % (
    span, len(P["events"]), len(P["memsets"]), len(P["snaps"])))
sl = [s for s in P["sleeps"] if s[0] >= t0]
print("wait-loop sleeps (0.1 s each, GLOBAL_LOCK held): %d = %.1f s = %.0f %% of the window" % (
    len(sl), 0.1 * len(sl), 100 * 0.1 * len(sl) / span))
# repeated identical meminfo values (watch events processed after the value was rewritten/coalesced)
last = {}
rep = 0
for t, d, v in P["events"]:
    if last.get(d) == v:
        rep += 1
    last[d] = v
print("meminfo events repeating the previous value of the same domain: %d of %d" % (rep, len(P["events"])))
# balloon response: after "mem-set domain D to V" at t, find the first later snapshot where
# |mem_current - V| <= 2 MiB; also the rate of approach between snapshots
reach = collections.defaultdict(list)
rates_down = []
rates_up = []
snaps = [(t, dd) for t, _, dd in P["snaps"]]
idx = 0
for (t, d, v) in P["memsets"]:
    while idx < len(snaps) and snaps[idx][0] <= t:
        idx += 1
    prev = None
    # mem_current right before the mem-set
    j = idx - 1
    if j >= 0 and d in snaps[j][1]:
        prev = snaps[j][1][d]["mem_current"]
    if prev is None or abs(prev - v) < 8 * MiB:
        continue
    k = idx
    while k < len(snaps) and snaps[k][0] - t < 10:
        dd = snaps[k][1]
        if d in dd and dd[d]["last_target"] != v:
            break  # target changed again before reached
        if d in dd and abs(dd[d]["mem_current"] - v) <= 2 * MiB:
            dt = snaps[k][0] - t
            reach["down" if v < prev else "up"].append((dt, abs(prev - v) / MiB))
            r = abs(prev - v) / MiB / max(dt, 0.001)
            (rates_down if v < prev else rates_up).append(r)
            break
        k += 1
for k, a in reach.items():
    dts = sorted(x[0] for x in a)
    mib = sorted(x[1] for x in a)
    print("balloon %-4s: %d target changes reached within 10 s: delay median %.2f s p90 %.2f s (step median %.0f MiB); "
          "apparent rate median %.0f MiB/s (upper bound of the delay: next snapshot)" % (
              k, len(a), dts[len(dts) // 2], dts[int(len(dts) * 0.9)], mib[len(mib) // 2],
              st.median(rates_down if k == "down" else rates_up)))
# per-domain summary at the end
t, xf, dd = P["snaps"][-1]
print("last snapshot: xen_free_mem-50MiB = %.0f MiB" % (xf / MiB))
for d, s in sorted(dd.items(), key=lambda x: int(x[0])):
    print("  dom %5s mem_max %5.0f MiB cur %5.0f last_target %5.0f used %s hotplug %s" % (
        d, s["mem_max"] / MiB, s["mem_current"] / MiB, s["last_target"] / MiB,
        "%5.0f" % (s["mem_used"] / MiB) if s["mem_used"] else " None", s["use_hotplug"]))
# meminfo events per domain and their size
per = collections.defaultdict(list)
lastv = {}
for t, d, v in P["events"]:
    if d in lastv and v != lastv[d]:
        per[d].append(abs(v - lastv[d]) / 1024.0)
    lastv[d] = v
print("meminfo changes per domain (count, rate/s, median |d used| MiB):")
for d, a in sorted(per.items(), key=lambda x: -len(x[1])):
    print("  dom %5s %4d %.2f/s median %.0f MiB" % (d, len(a), len(a) / span, st.median(a)))
