import statistics as st
rows = [l.split() for l in open("sample100.csv") if l[0] not in "t#"]
R = []
for r in rows:
    d = dict(t=float(r[0]), tgt=int(r[1]), cur=int(r[2]), free=int(r[4]), buf=int(r[5]), cached=int(r[6]), swt=int(r[7]), swf=int(r[8]), pcp=int(r[12]) * 4)
    d["used"] = d["cur"] - d["buf"] - d["cached"] - d["free"] + d["swt"] - d["swf"]
    R.append(d)
M = 1024.0
dt = st.median(b["t"] - a["t"] for a, b in zip(R, R[1:]))
print("samples %d, median period %.1f ms" % (len(R), dt * 1000))
def at(t):  # index of first sample with time >= t
    lo, hi = 0, len(R) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if R[mid]["t"] < t: lo = mid + 1
        else: hi = mid
    return lo
# target-change events
ev = [(i, R[i]["tgt"] - R[i - 1]["tgt"]) for i in range(1, len(R)) if R[i]["tgt"] != R[i - 1]["tgt"]]
print("target changes: %d (%.2f/s), gross %.0f MiB" % (len(ev), len(ev) / R[-1]["t"], sum(abs(d) for _, d in ev) / M))
own = notown = 0; A = []; B = []
for i, d in ev:
    t = R[i]["t"]
    if t < 0.5 or t > R[-1]["t"] - 0.6: continue
    pre = R[at(t - 0.02)]["used"] - R[at(t - 0.30)]["used"]     # used change in the 300 ms BEFORE the target moved
    # skip if another target change within the next 0.4 s (keep isolated events only)
    nxt = [j for j, _ in ev if j > i and R[j]["t"] - t < 0.4]
    prv = [j for j, _ in ev if j < i and t - R[j]["t"] < 0.3]
    post_used = R[at(t + 0.40)]["used"] - R[at(t - 0.02)]["used"]
    post_cur = R[at(t + 0.40)]["cur"] - R[at(t - 0.02)]["cur"]
    post_pcp = R[at(t + 0.40)]["pcp"] - R[at(t - 0.02)]["pcp"]
    rec = (d / M, pre / M, post_cur / M, post_used / M, post_pcp / M, bool(nxt or prv))
    if abs(pre) >= 15000: own += 1; A.append(rec)
    else: notown += 1; B.append(rec)
print("target changes preceded (300 ms) by an own used change >= 15 MB: %d; not preceded (caused by other qubes): %d" % (own, notown))
def fit(recs, xi, yi, label):
    xs = [r[xi] for r in recs]; ys = [r[yi] for r in recs]
    if len(xs) < 5: print(label, "too few"); return
    sxx = sum(x * x for x in xs); sxy = sum(x * y for x, y in zip(xs, ys))
    mx, my = st.mean(xs), st.mean(ys)
    import math
    c = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys) or 1)
    print("%s: n=%d slope(through 0)=%.2f corr=%+.2f mean|x|=%.0f MiB mean|y|=%.0f MiB" % (label, len(xs), sxy / sxx if sxx else 0, c, st.mean(abs(x) for x in xs), st.mean(abs(y) for y in ys)))
iso = [r for r in B if not r[5]]
fit(B, 2, 3, "NOT-own target changes: d used(next 400 ms) vs d current(next 400 ms)")
fit(iso, 2, 3, "  same, isolated events only")
fit(B, 2, 4, "NOT-own target changes: d pcp-free(next 400 ms) vs d current")
fit(B, 0, 2, "NOT-own: d current(next 400 ms) vs d target (balloon follows target)")
print("pcp free MiB: min %.0f median %.0f max %.0f" % (min(r["pcp"] for r in R) / M, st.median(r["pcp"] for r in R) / M, max(r["pcp"] for r in R) / M))
