import sys, random
import sim as S
import stress as ST
from logparse import parse
import replay11121 as R
ST.TREE = "/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/qubes-core-admin"
MiB = S.MiB
P = parse("qmemman2.log")
for variant, interval in (("base", None), ("full", 5), ("growth", 5)):
    sim, span = R.build("variants/" + variant, ST.TREE, P, interval, 1000, False)
    sim.run(span + 0.5); r = sim.summary(span)
    print("#11121 replay %-6s rebal %4d memsets %5d gross %6.1f GiB lock-busy %3.0f%% stuck %d" % (variant, r["balances"], r["memsets"], r["gross_target_mib"] / 1024, 100 * r["lock_busy_frac"], r["stuck_balance"]), flush=True)
def run(total, nq, delta, dur, maxmem, base_used, seeds, others_max=4000):
    for variant, n in (("base", None), ("full", 5), ("growth", 5)):
        acc = dict(press=0.0, pmax=0.0, below=0.0, minhead=1e9, rebal=0, per=[])
        for seed in seeds:
            rnd = random.Random(seed)
            qubes = [(ST.ramp(800, 40.0 + rnd.random() * 5, dur, delta, t_back=62.0), maxmem)]
            qubes += [(ST.osc(rnd.randint(*base_used), rnd), others_max) for _ in range(nq - 1)]
            sim = ST.machine(variant, total, qubes, n, seed=seed)
            r = ST.measure(sim, 90.0, "1")
            acc["press"] += r["pressure_qs"]; acc["pmax"] = max(acc["pmax"], r["pressure_max_mib"]); acc["below"] += r["below15_qs"]
            acc["minhead"] = min(acc["minhead"], r["dom_headroom_min_mib"]); acc["rebal"] += r["balances"]; acc["per"].append(round(r["pressure_qs"], 1))
        yield variant, acc
for c in [
          ("16G 6q +3GiB/3s (1 GiB/s)", 16384, 6, 3072, 3.0, 8000, (350, 800)),
          ("16G 6q +3GiB/1.5s (2 GiB/s)", 16384, 6, 3072, 1.5, 8000, (350, 800)),
          ("16G 10q +2GiB/1s", 16384, 10, 2048, 1.0, 8000, (350, 800))]:
    for v, a in run(*c[1:], seeds=range(1, 7)):
        print("%-28s %-6s 6 seeds: rebal %5d | grower min-headroom %+6.0f MiB | below-pref>15MiB %5.2f qs | memory<demand %5.2f qs (max %4.0f MiB) %s" % (
            c[0], v, a["rebal"], a["minhead"], a["below"], a["press"], a["pmax"], a["per"]), flush=True)
