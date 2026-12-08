import sys
sys.argv = [sys.argv[0]]
exec(open("mystress2.py").read().split("cases = [")[0])
cases = [("16G 6q +1GiB/2s (0.5 GiB/s)", 16384, 6, 1024, 2.0, 8000, (350, 800)),
         ("16G 6q +2GiB/2s (1 GiB/s)", 16384, 6, 2048, 2.0, 8000, (350, 800)),
         ("16G 6q +3GiB/3s (1 GiB/s)", 16384, 6, 3072, 3.0, 8000, (350, 800)),
         ("16G 6q +3GiB/6s (0.5 GiB/s)", 16384, 6, 3072, 6.0, 8000, (350, 800)),
         ("32G 8q +3GiB/1.5s (2 GiB/s)", 32768, 8, 3072, 1.5, 8000, (350, 1200)),
         ("32G 8q +3GiB/3s (1 GiB/s)", 32768, 8, 3072, 3.0, 8000, (350, 1200))]
for c in cases:
    o = run(*c[1:], seeds=range(1, 7), others_max=8000 if c[1] > 20000 else 4000)
    for v in ("base", "full"):
        a = o[v]
        print("%-30s %-5s 6 seeds: rebal %5d | grower min-headroom %+6.0f MiB | below-pref>15MiB %6.2f qs | memory<demand %5.2f qs (max %4.0f MiB) per-seed %s" % (
            c[0], v, a["rebal"], a["minhead"], a["below"], a["press"], a["pmax"], a["per"]), flush=True)
