import sys, statistics as st
rows = [l.split() for l in open("sample.csv") if l[0] not in "t#"]
R = [dict(t=float(r[0]), tgt=int(r[1]), cur=int(r[2]), tot=int(r[3]), free=int(r[4]), buf=int(r[5]), cached=int(r[6]),
          swt=int(r[7]), swf=int(r[8]), srec=int(r[9]), shm=int(r[10]), avail=int(r[11]), pcp=int(r[12]) * 4, high=int(r[13]) * 4) for r in rows]
for r in R:
    r["used"] = r["cur"] - r["buf"] - r["cached"] - r["free"] + r["swt"] - r["swf"]      # meminfo-writer.c:79
    r["used_pcp"] = r["used"] - r["pcp"]                                                   # counting per-cpu free pages as free
M = 1024.0
tch = [(a, b) for a, b in zip(R, R[1:]) if a["tgt"] != b["tgt"]]
gross = sum(abs(b["tgt"] - a["tgt"]) for a, b in tch)
print("samples %d over %.0f s; target changes seen at 10 Hz: %d (%.2f/s), gross %.0f MiB, net %+.0f MiB" % (
    len(R), R[-1]["t"], len(tch), len(tch) / R[-1]["t"], gross / M, (R[-1]["tgt"] - R[0]["tgt"]) / M))
print("target/pref now: target %.0f MiB, used %.0f MiB, target/(1.3*used) = %.3f" % (R[-1]["tgt"] / M, R[-1]["used"] / M, R[-1]["tgt"] / (1.3 * R[-1]["used"])))
print("pcp free pages: min %.0f median %.0f max %.0f MiB; sum(pcp high) max %.0f MiB" % (
    min(r["pcp"] for r in R) / M, st.median(r["pcp"] for r in R) / M, max(r["pcp"] for r in R) / M, max(r["high"] for r in R) / M))
def writes(key):
    prev = R[0][key]; n = 0; seq = []
    for r in R[1:]:
        u = r[key]; d = abs(u - prev)
        if d > 30000 or (u > prev and u / 10 > (r["cur"] + 12) / 13 and d > 15000):
            n += 1; seq.append((r["t"], u - prev)); prev = u
    return n, seq
n1, s1 = writes("used"); n2, s2 = writes("used_pcp")
print("emulated meminfo-writer writes (30 MB / 15 MB rule): %d with the real formula, %d if per-cpu free pages counted as free" % (n1, n2))
# does 'used' move right after the target moved (feedback), beyond what it did before?
import math
def corr(x, y):
    mx, my = st.mean(x), st.mean(y); sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy) if sx and sy else float("nan")
dt = [b["tgt"] - a["tgt"] for a, b in zip(R, R[1:])]
du = [b["used"] - a["used"] for a, b in zip(R, R[1:])]
dp = [b["pcp"] - a["pcp"] for a, b in zip(R, R[1:])]
dc = [b["cur"] - a["cur"] for a, b in zip(R, R[1:])]
for lag in (-3, -2, -1, 0, 1, 2, 3, 5):
    if lag >= 0: x, y = dt[:len(dt) - lag], du[lag:]
    else: x, y = dt[-lag:], du[:lag]
    print("corr(d target[t], d used[t%+d]) = %+.2f" % (lag, corr(x, y)))
print("corr(d current, d pcp) same sample = %+.2f ; std(d used)=%.1f MiB std(d pcp)=%.1f MiB" % (corr(dc, dp), st.pstdev(du) / M, st.pstdev(dp) / M))
print("used: min %.0f max %.0f MiB; lag of current behind target: max |target-current| %.0f MiB, samples with target!=current %d" % (
    min(r["used"] for r in R) / M, max(r["used"] for r in R) / M, max(abs(r["tgt"] - r["cur"]) for r in R) / M, sum(1 for r in R if r["tgt"] != r["cur"])))
own = 0
for t, d in s1:
    pass
