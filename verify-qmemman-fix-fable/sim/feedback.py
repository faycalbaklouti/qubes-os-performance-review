# Is the reported "used" of the oscillating qubes in the #11121 log driven by qmemman own target changes?
from logparse import parse
import bisect, statistics
P = parse("qmemman2.log")
ms = {}
for t, d, v in P["memsets"]:
    ms.setdefault(d, []).append((t, v))
ev = {}
for t, d, v in P["events"]:
    ev.setdefault(d, []).append((t, v * 1024))
for d in sorted(ev, key=lambda d: -len(ev[d])):
    e = ev[d]; m = ms.get(d, [])
    if len(e) < 20 or len(m) < 5: 
        print("dom", d, "meminfo events", len(e), "mem-sets", len(m), "(target changes: %d)" % sum(1 for i in range(1, len(m)) if m[i][1] != m[i-1][1])); continue
    mt = [x[0] for x in m]
    pairs = []
    for i in range(1, len(e)):
        du = e[i][1] - e[i-1][1]
        if du == 0: continue
        # net target change of this domain between the two meminfo reports
        a = bisect.bisect_right(mt, e[i-1][0]) - 1; b = bisect.bisect_right(mt, e[i][0]) - 1
        if a < 0 or b < 0 or a == b: continue
        dt = m[b][1] - m[a][1]
        if dt: pairs.append((dt / 2**20, du / 2**20))
    if len(pairs) < 10: continue
    xs = [p[0] for p in pairs]; ys = [p[1] for p in pairs]
    mx, my = statistics.mean(xs), statistics.mean(ys)
    cov = sum((x - mx) * (y - my) for x, y in pairs); vx = sum((x - mx) ** 2 for x in xs); vy = sum((y - my) ** 2 for y in ys)
    same = sum(1 for x, y in pairs if (x > 0) == (y > 0))
    print("dom %s: %d meminfo changes with a target change in between: corr(d target, d used) = %+.2f, slope %+.3f MiB used per MiB target, same sign %d/%d; median |d target| %.0f MiB, median |d used| %.0f MiB; target changes total %d" % (
        d, len(pairs), cov / (vx * vy) ** 0.5, cov / vx, same, len(pairs), statistics.median(abs(x) for x in xs), statistics.median(abs(y) for y in ys),
        sum(1 for i in range(1, len(m)) if m[i][1] != m[i-1][1])))
