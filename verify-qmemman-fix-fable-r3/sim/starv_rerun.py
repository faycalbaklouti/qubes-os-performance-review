import sys
sys.path.insert(0, "/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/sim")
import stress as ST
ST.TREE = "/dev/shm/fable-r3/trees/r3series"
import starvation as SV
i = int(sys.argv[1]); c = SV.CASES[i]
for variant, n in SV.VARIANTS:
    a = SV.run(*c[1:], variant, n)
    print("%-30s %-6s %d seeds: rebal %5d | grower min-headroom %+6.0f MiB | below-pref>15MiB %6.2f qs | "
          "memory<demand %5.2f qs (max %4.0f MiB) per-seed %s" % (c[0], variant, len(c[7]), a["rebal"], a["minhead"], a["below"], a["press"], a["pmax"], a["per"]))
