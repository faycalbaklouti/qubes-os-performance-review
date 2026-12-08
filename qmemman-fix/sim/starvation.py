# qmemman-fix: MODEL. Fable's starvation cases (verify-qmemman-fix-fable/sim/mystress2-4.py: same
# machines, growth shapes and seeds) re-run with the real code of base / v1 / final / series.
# One qube grows (ramp starting at 40-45 s), the others oscillate; 1 GiB/s balloons.
import random
import sys

import sim as S
import stress as ST

MiB = S.MiB
VARIANTS = (("base", None), ("v1", 5), ("final", 5), ("series", 5))
CASES = [  # name, total MiB, qubes, growth MiB, growth s, grower maxmem, others' base use, seeds, others maxmem
    ("16G 6q +1GiB/2s (0.5 GiB/s)", 16384, 6, 1024, 2.0, 8000, (350, 800), range(1, 7), 4000),
    ("16G 6q +2GiB/2s (1 GiB/s)", 16384, 6, 2048, 2.0, 8000, (350, 800), range(1, 7), 4000),
    ("16G 6q +3GiB/3s (1 GiB/s)", 16384, 6, 3072, 3.0, 8000, (350, 800), range(1, 7), 4000),
    ("16G 6q +3GiB/6s (0.5 GiB/s)", 16384, 6, 3072, 6.0, 8000, (350, 800), range(1, 7), 4000),
    ("16G 6q +3GiB/1.5s (2 GiB/s)", 16384, 6, 3072, 1.5, 8000, (350, 800), range(1, 7), 4000),
    ("16G 10q +2GiB/1s", 16384, 10, 2048, 1.0, 8000, (350, 800), range(1, 7), 4000),
    ("32G 8q +3GiB/1.5s (2 GiB/s)", 32768, 8, 3072, 1.5, 8000, (350, 1200), range(1, 7), 8000),
    ("32G 8q +3GiB/3s (1 GiB/s)", 32768, 8, 3072, 3.0, 8000, (350, 1200), range(1, 7), 8000),
    ("8G 5q +1GiB/1s", 8192, 5, 1024, 1.0, 4000, (350, 600), range(1, 9), 4000),
    ("64G 24q +3GiB/1.5s", 65536, 24, 3072, 1.5, 8000, (350, 1200), range(1, 9), 8000),
]


def run(total, nq, delta, dur, maxmem, base_used, seeds, others_max, variant, n):
    acc = dict(press=0.0, pmax=0.0, below=0.0, minhead=1e9, rebal=0, per=[])
    for seed in seeds:
        rnd = random.Random(seed)
        qubes = [(ST.ramp(800, 40.0 + rnd.random() * 5, dur, delta, t_back=62.0), maxmem)]
        qubes += [(ST.osc(rnd.randint(*base_used), rnd), others_max) for _ in range(nq - 1)]
        sim = ST.machine(variant, total, qubes, n, seed=seed)
        r = ST.measure(sim, 90.0, "1")
        acc["press"] += r["pressure_qs"]
        acc["pmax"] = max(acc["pmax"], r["pressure_max_mib"])
        acc["below"] += r["below15_qs"]
        acc["minhead"] = min(acc["minhead"], r["dom_headroom_min_mib"])
        acc["rebal"] += r["balances"]
        acc["per"].append(round(r["pressure_qs"], 1))
    return acc


if __name__ == "__main__":
    for c in CASES:
        res = {}
        for variant, n in VARIANTS:
            a = res[variant] = run(*c[1:], variant, n)
            print("%-30s %-6s %d seeds: rebal %5d | grower min-headroom %+6.0f MiB | below-pref>15MiB %6.2f qs | "
                  "memory<demand %5.2f qs (max %4.0f MiB) per-seed %s" % (
                      c[0], variant, len(c[7]), a["rebal"], a["minhead"], a["below"], a["press"], a["pmax"], a["per"]),
                  flush=True)
        worse = [v for v in ("final", "series") if res[v]["press"] > res["base"]["press"] + 1e-9]
        print("%-30s final/series short of memory longer than today: %s" % (c[0], worse or "no"), flush=True)
