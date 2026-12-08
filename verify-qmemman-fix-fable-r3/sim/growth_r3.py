# round 3: is a legitimately growing qube denied the immediate balance by the clamp / "target at maxmem" guard?
# Implementer's simulator (real systemstate.py + qmemmand.py of each variant), my cases. r2 = round-2 commit, final = round-3.
import random, sys
SIMDIR = "/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/sim"
sys.path.insert(0, SIMDIR)
import sim as S
import stress as ST
ST.TREE = "/dev/shm/fable-r3/trees/r3series"
MiB = S.MiB
VARIANTS = (("base", None), ("r2", 5), ("final", 5), ("series", 5))

def build(variant, n, seed, total, nq, grower, others_used, others_max, dom0=None, raise_at=None):
    rnd = random.Random(seed)
    t0 = 40.0 + rnd.random() * 5
    base, delta, dur, gmax = grower
    sim = S.Sim("variants/%s/systemstate.py" % variant, ST.TREE, total, interval=n, seed=seed)
    d0fn = ST.const(1500) if dom0 is None else ST.ramp(1500, t0, dom0[1], dom0[0], t_back=62.0)
    d0max = 4096 * MiB if dom0 is None or dom0[2] else None
    sim.add_guest(S.Guest("0", 2048 * MiB, d0max, used_fn=d0fn, hotplug=False, rate=1000 * MiB))
    gfn = ST.ramp(base, t0, dur, delta, t_back=62.0) if delta else ST.osc(base, rnd)
    g = S.Guest("1", 400 * MiB, (raise_at[0] if raise_at else gmax) * MiB, used_fn=gfn, rate=1000 * MiB)
    sim.add_guest(g)
    for i in range(nq - 1):
        sim.add_guest(S.Guest(str(i + 2), 400 * MiB, others_max * MiB, used_fn=ST.osc(rnd.randint(*others_used), rnd), rate=1000 * MiB))
    sim.add_guest(S.Guest("90", 400 * MiB, 400 * MiB, hotplug=False))
    sim.queue.append(("domlist",))
    if raise_at:  # qvm-prefs maxmem on a running hotplug qube: qubesd rewrites memory/hotplug-max
        sim.at(t0 + raise_at[1], lambda: setattr(g, "mem_max", gmax * MiB))
    return sim

CASES = [  # name, total, qubes, (grower base use, growth, s, maxmem), others use, others maxmem, dom0 growth (MiB, s, has static-max), maxmem raise (old, s after growth start)
    ("16G 6q grower maxmem 4000 +3GiB/3s", 16384, 6, (800, 3072, 3.0, 4000), (350, 800), 4000, None, None),
    ("16G 6q grower maxmem 4000 +3.6GiB/3s (over maxmem)", 16384, 6, (800, 3700, 3.0, 4000), (350, 800), 4000, None, None),
    ("16G 6q grower maxmem 4000 +3GiB/1.5s", 16384, 6, (800, 3072, 1.5, 4000), (350, 800), 4000, None, None),
    ("8G 5q grower maxmem 2000 +1.5GiB/1.5s (over maxmem)", 8192, 5, (600, 1536, 1.5, 2000), (350, 600), 4000, None, None),
    ("32G 8q grower maxmem 4000 +3GiB/1.5s", 32768, 8, (800, 3072, 1.5, 4000), (350, 1200), 8000, None, None),
    ("16G 6q maxmem raised 1500->8000 at growth start, +3GiB/3s", 16384, 6, (800, 3072, 3.0, 8000), (350, 800), 4000, None, (1500, 0.0)),
    ("16G 6q maxmem raised 1500->8000 1 s into growth, +3GiB/3s", 16384, 6, (800, 3072, 3.0, 8000), (350, 800), 4000, None, (1500, 1.0)),
    ("16G 6q dom0 (static-max 4096) +2GiB/2s", 16384, 6, (800, 0, 1, 4000), (350, 800), 4000, (2048, 2.0, True), None),
    ("16G 6q dom0 (no static-max) +2GiB/2s", 16384, 6, (800, 0, 1, 4000), (350, 800), 4000, (2048, 2.0, False), None),
    ("16G 10q dom0 (no static-max) +3GiB/2s", 16384, 10, (800, 0, 1, 4000), (350, 800), 4000, (3072, 2.0, False), None),
]
only = sys.argv[1:] 
for ci, c in enumerate(CASES):
    if only and str(ci) not in only: continue
    watch = "0" if c[6] else "1"
    for variant, n in VARIANTS:
        press = pmax = 0.0; bal = 0; per = []; below = 0.0
        for seed in range(1, 7):
            sim = build(variant, n, seed, *c[1:])
            r = ST.measure(sim, 90.0, watch)
            press += r["pressure_qs"]; pmax = max(pmax, r["pressure_max_mib"]); bal += r["balances"]; below += r["below15_qs"]
            per.append(round(r["pressure_qs"], 1))
        print("%-58s %-6s rebal %5d | below-pref>15MiB %5.2f qs | memory<demand %5.2f qs (max %4.0f MiB) %s" % (c[0], variant, bal, below, press, pmax, per), flush=True)
