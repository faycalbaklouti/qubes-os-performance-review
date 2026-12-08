# G: can a qube switch the 5 s rate limit off for everybody?  postpone_balance() does not postpone when
# "some domain mem_used grew > 300 MiB since the last applied balance".  mem_used is the raw number the qube
# writes (int(meminfo)*1024, unbounded), so a qube that just writes an ever larger number keeps that true.
# Its own pref is capped at its maxmem, so its own target never changes.
# Modes: none (attacker qube idle), counter (one qube counts up), counter+osc (a second qube also alternates low/high)
import random, sys
from r2common import *
mode = sys.argv[1]; seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
rnd = random.Random(seed)
w = World(16384)
doms = [("0", 4096, 1500), ("1", 8000, 800), ("2", 8000, 700), ("3", 8000, 900), ("4", 8000, 600), ("9", 1000, 700), ("8", 4000, 500)]
for d, mx, used in doms: w.xen.add_domain(d, 1000 * MB, mx * MB)
w.domlist()
used = {d: u for d, _, u in doms}
for d in used: w.meminfo(d, used[d])
w.run_timers(w.now + 30)
w.applied = w.memsets = w.gross = w.timer_runs = 0
counter = 700
t_end = w.now + 60
tick = 0
while w.now < t_end:
    tick += 1
    for d in ("1", "2", "3", "4"):            # honest qubes: small usage changes (30-80 MiB steps), 1 report/s each on average
        if rnd.random() < 0.1:
            base = dict((x, u) for x, _, u in doms)[d]
            used[d] = min(base + 400, max(base - 200, used[d] + rnd.choice((-1, 1)) * rnd.randint(30, 80)))
            w.meminfo(d, used[d])
    if mode in ("counter", "counter+osc"):
        counter += 301                          # MiB; far above the qube maxmem of 1000 MiB
        w.meminfo("9", counter)
    if mode == "counter+osc":
        w.meminfo("8", 500 if tick % 2 else 2500)
    if mode == "toggle":                        # first-report bypass: invalid meminfo, then a valid low/high value
        if tick % 2: w.meminfo_raw("8", b"x")
        else: w.meminfo("8", 500 if tick % 4 else 2500)
    if mode == "sawtooth":                      # one honest-looking qube (maxmem 4000): +301 MiB per report up to its maxmem, then back to 300
        saw = globals().get("saw", 300) + 301
        if saw * 1.3 > 4000 + 400: saw = 300
        globals()["saw"] = saw
        w.meminfo("8", saw)
    if mode == "osc-only":
        w.meminfo("8", 500 if tick % 2 else 2500)
    w.run_timers(w.now + 0.1)
t9 = [v for d, v in w.xen.target_writes if d == "9"]
print("%-8s %-12s seed %d: applied balances %4d in 60 s (%.1f/s) | target writes %5d | gross %6.1f GiB | timer runs %3d | attacker qube 9 target changes: %d" % (
    os.path.basename(TREE), mode, seed, w.applied, w.applied / 60, w.memsets, w.gross / 1024**3, w.timer_runs, len(set(t9[-50:])) - 1 if t9 else 0))
