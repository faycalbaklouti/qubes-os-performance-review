import sys
exec(open("growth_r3.py").read().split("only = sys.argv")[0])
variant = sys.argv[1]; n = None if variant == "base" else 5
c = CASES[5]
sim = build(variant, n, 1, *c[1:])
g = sim.guests["1"]
real = sim.ss.do_balance
log = []
def wrap():
    before = sim.stats.get("balances", 0)
    real()
sim.run(40.0)
t = 40.0
import random
rnd = random.Random(1); t0 = 40.0 + rnd.random() * 5
print(variant, "growth+raise at t0=%.2f" % t0)
last = None
while t < t0 + 6.0:
    t += 0.1
    sim.run(t)
    d = sim.ss.dom_dict["1"]
    row = (d.last_target // MiB, (d.mem_max or 0) // MiB)
    if t >= t0 - 0.3:
        print("t-t0=%+5.1f used %5d reported %5s mem %5d target %5d qmm.mem_max %5d xen.maxmem %5d defer=%s" % (
            t - t0, g.used_now(sim.t) // MiB, (d.mem_used or 0) // MiB, g.mem // MiB, d.last_target // MiB, (d.mem_max or 0) // MiB, g.maxmem_xen // MiB,
            None if sim.ss.deferred_balance_time is None else round(sim.ss.deferred_balance_time - sim.t, 1)))
