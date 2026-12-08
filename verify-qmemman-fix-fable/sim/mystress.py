# verify-qmemman-fix-fable: extra MODEL cases (same simulator as the report, real decision code).
import random, sys
import sim as S
import stress as ST
ST.TREE = "/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/qubes-core-admin"
MiB = S.MiB
VAR = (("base", None), ("full", 5))

def show(name, variant, r, extra=""):
    print("%-34s %-5s rebal %4d gross %6.0f MiB stuck %2d lock-busy %3.0f%% | min-headroom %+6.0f below>15MiB %5.2f qs pressure %5.2f qs (max %4.0f MiB) xenfree-min %4.0f %s" % (
        name, variant, r["balances"], r["gross_target_mib"], r["stuck_balance"], 100 * r["lock_busy_frac"], r["headroom_min_mib"],
        r["below15_qs"], r["pressure_qs"], r["pressure_max_mib"], r["free_min_mib"], extra), flush=True)

def case_grow(name, total, nq, delta, dur, maxmem=8000, rate=1000, grower_dom0=False, flood=False, base_used=(350, 1200)):
    for variant, n in VAR:
        rnd = random.Random(5)
        if grower_dom0:
            qubes = [(ST.osc(rnd.randint(*base_used), rnd), 4000) for _ in range(nq)]
        else:
            qubes = [(ST.ramp(800, 40.0, dur, delta, t_back=62.0), maxmem)]
            qubes += [(ST.osc(rnd.randint(*base_used), rnd), 4000) for _ in range(nq - 1)]
        if flood:
            qubes[-1] = (ST.osc(600, rnd, lo=90, hi=110, pmin=0.1, pmax=0.1), 4000)
        sim = ST.machine(variant, total, qubes, n, rate=rate)
        for g in sim.guests.values():
            g.rate = rate * MiB
        if grower_dom0:
            sim.guests["0"].used_fn = ST.ramp(1500, 40.0, dur, delta, t_back=62.0)
            sim.guests["0"].mem_max = 8192 * MiB if delta > 1500 else 4096 * MiB
        dom = "0" if grower_dom0 else "1"
        r = ST.measure(sim, 90.0, dom)
        show(name, variant, r, "| grower min-headroom %+5.0f MiB, its pressure %.2f qs" % (r["dom_headroom_min_mib"], sim.pressure.get(dom, 0)))

case_grow("rich 64G: +3GiB in 1.5s", 65536, 8, 3072, 1.5)
case_grow("rich 64G: +3GiB in 1.5s, flooder", 65536, 8, 3072, 1.5, flood=True)
case_grow("rich 64G: +3GiB/1.5s, 200MiB/s balloons", 65536, 8, 3072, 1.5, rate=200)
case_grow("16G 10q: +2GiB in 1s", 16384, 10, 2048, 1.0, base_used=(350, 800))
case_grow("16G 10q: +2GiB in 1s, flooder", 16384, 10, 2048, 1.0, base_used=(350, 800), flood=True)
case_grow("16G 10q: +2GiB/1s, 200MiB/s balloons", 16384, 10, 2048, 1.0, base_used=(350, 800), rate=200)
case_grow("16G 10q: dom0 +1.2GiB in 2s", 16384, 10, 1200, 2.0, grower_dom0=True, base_used=(350, 800))
case_grow("16G 10q: dom0 +1.2GiB/2s, flooder", 16384, 10, 1200, 2.0, grower_dom0=True, base_used=(350, 800), flood=True)
case_grow("8G 5q: +1GiB in 1s", 8192, 5, 1024, 1.0, maxmem=4000, base_used=(350, 600))
