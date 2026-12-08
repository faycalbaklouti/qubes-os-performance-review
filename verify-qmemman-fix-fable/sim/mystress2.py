import random, sys
import sim as S
import stress as ST
ST.TREE = "/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/qubes-core-admin"
MiB = S.MiB
def run(total, nq, delta, dur, maxmem, base_used, seeds, rate=1000, others_max=4000):
    out = {}
    for variant, n in (("base", None), ("full", 5)):
        acc = dict(press=0.0, pmax=0.0, below=0.0, minhead=1e9, rebal=0, worse=0)
        for seed in seeds:
            rnd = random.Random(seed)
            qubes = [(ST.ramp(800, 40.0 + rnd.random() * 5, dur, delta, t_back=62.0), maxmem)]
            qubes += [(ST.osc(rnd.randint(*base_used), rnd), others_max) for _ in range(nq - 1)]
            sim = ST.machine(variant, total, qubes, n, seed=seed, rate=rate)
            r = ST.measure(sim, 90.0, "1")
            acc["press"] += r["pressure_qs"]; acc["pmax"] = max(acc["pmax"], r["pressure_max_mib"]); acc["below"] += r["below15_qs"]
            acc["minhead"] = min(acc["minhead"], r["dom_headroom_min_mib"]); acc["rebal"] += r["balances"]
            acc.setdefault("per", []).append(round(r["pressure_qs"], 2))
        out[variant] = acc
    return out
cases = [("8G 5q +1GiB/1s", 8192, 5, 1024, 1.0, 4000, (350, 600)),
         ("8G 5q +1.5GiB/1s", 8192, 5, 1536, 1.0, 4000, (350, 600)),
         ("16G 10q +2GiB/1s", 16384, 10, 2048, 1.0, 8000, (350, 800)),
         ("16G 6q +3GiB/1.5s", 16384, 6, 3072, 1.5, 8000, (350, 800)),
         ("64G 24q(max 8000) +3GiB/1.5s", 65536, 24, 3072, 1.5, 8000, (350, 1200)),
         ("32G 12q(max 8000) +4GiB/2s", 32768, 12, 4096, 2.0, 8000, (350, 1200))]
for c in cases:
    om = 8000 if "max 8000" in c[0] else 4000
    o = run(*c[1:], seeds=range(1, 9), others_max=om)
    for v in ("base", "full"):
        a = o[v]
        print("%-30s %-5s 8 seeds: rebal %5d | grower min-headroom %+6.0f MiB | below-pref>15MiB %6.2f qs | memory<demand %5.2f qs (max %4.0f MiB) per-seed %s" % (
            c[0], v, a["rebal"], a["minhead"], a["below"], a["press"], a["pmax"], a["per"]), flush=True)
