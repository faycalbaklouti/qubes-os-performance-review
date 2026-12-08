# round 3: ways to keep the growth bypass on after the clamp + "target at maxmem" guard.
# Same machine and honest load as adv_g_counter.py; attackers are qubes 8 and 7 (maxmem 4000) and 9 (maxmem 1000).
import random, sys
from r2common import *
DT = float(os.environ.get('DT', '0.1'))
mode = sys.argv[1]; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rnd = random.Random(seed)
w = World(16384)
doms = [("0", 4096, 1500), ("1", 8000, 800), ("2", 8000, 700), ("3", 8000, 900), ("4", 8000, 600), ("9", 1000, 700), ("8", 4000, 300), ("7", 4000, 300)]
for d, mx, used in doms: w.xen.add_domain(d, 1000 * MB, mx * MB)
w.domlist()
used = {d: u for d, _, u in doms}
for d in used: w.meminfo(d, used[d])
w.run_timers(w.now + 30)
w.applied = w.memsets = w.gross = w.timer_runs = 0
per = {}
_ms = w.ss.mem_set
def _m(domid, val):
    per[domid] = per.get(domid, 0) + abs(val - w.ss.dom_dict[domid].last_target); _ms(domid, val)
w.ss.mem_set = _m
t_end = w.now + 60
tick = 0; stair = 300; cnt = 300
while w.now < t_end:
    tick += 1
    for d in ("1", "2", "3", "4"):
        if rnd.random() < 0.1 * DT / 0.1:
            base = dict((x, u) for x, _, u in doms)[d]
            used[d] = min(base + 400, max(base - 200, used[d] + rnd.choice((-1, 1)) * rnd.randint(30, 80)))
            w.meminfo(d, used[d])
    if mode == "osc2":            # two colluding qubes, out of phase: each one's rise makes the balance that records the other one low
        ph = tick % 4
        if ph == 0: w.meminfo("8", 2000)
        if ph == 1: w.meminfo("8", 300)
        if ph == 2: w.meminfo("7", 2000)
        if ph == 3: w.meminfo("7", 300)
    if mode == "osc2-small":      # same with the smallest step that counts (301 MiB), reported use stays far below maxmem
        ph = tick % 4
        if ph == 0: w.meminfo("8", 601)
        if ph == 1: w.meminfo("8", 300)
        if ph == 2: w.meminfo("7", 601)
        if ph == 3: w.meminfo("7", 300)
    if mode == "osc1":            # one qube alone doing the same
        w.meminfo("8", 2000 if tick % 2 == 0 else 300)
    if mode == "stair":           # one qube climbs 301 MiB per report up to its maxmem, then drops and waits for the next balance
        stair += 301
        if stair > 4000: stair = 300
        w.meminfo("8", stair)
    if mode == "counter-below":   # counter of adv_g, but in a qube whose target is below its maxmem (reports low first)
        cnt += 301
        w.meminfo("8", cnt)
    if mode == "counter+osc1":    # round-2 killer: qube 9 counts up without limit, qube 8 oscillates
        cnt += 301
        w.meminfo("9", cnt); w.meminfo("8", 2000 if tick % 2 == 0 else 300)
    if mode == "toggle-huge":     # value above 2^40 KiB (rejected by series commit 5; plain garbage on other trees) / valid value
        if tick % 2: w.meminfo_raw("8", b"9" * 14 if "series" in TREE else b"x")
        else: w.meminfo("8", 300 if tick % 4 else 2000)
    w.run_timers(w.now + DT)


print("%-9s %-11s ticks %d applied %d gross GiB: attackers(7,8) %.1f honest(1-4) %.1f dom0 %.1f q9 %.1f | targets now MiB %s" % (os.path.basename(TREE), mode, tick, w.applied, (per.get("7",0)+per.get("8",0))/2**30, sum(per.get(d,0) for d in "1234")/2**30, per.get("0",0)/2**30, per.get("9",0)/2**30, {d: w.ss.dom_dict[d].last_target//MB for d in sorted(w.ss.dom_dict)}))
