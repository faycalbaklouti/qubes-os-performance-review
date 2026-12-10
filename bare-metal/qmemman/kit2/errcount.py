
import json, re
from pathlib import Path
JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
def count(d, a=None, b=None):
    n_small = n_below = n_err_other = n_bal = 0; first = None
    for l in (d/"journal-unit.txt").read_text(errors="replace").splitlines():
        m = JRE.match(l)
        if not m: continue
        t, msg = float(m[1]), m[5]
        if a is not None and not (a <= t < b): continue
        if "too small to satisfy assignments" in msg:
            n_small += 1; first = first or msg[:140]
        elif "below acceptable value" in msg: n_below += 1
        elif msg.startswith("stat: xenfree="): n_bal += 1
    return n_bal, n_small, n_below
R = Path("/srv/qubes-lab/runs/perf2-bm-20261210/qmemman/runs")
print("bare metal (inside [T0,T1)): balances, too_small_lines, below_acceptable_lines")
for arm in ["s1w1-stock","s1w2-patched","s1w3-stock","s2w1-stock","s2w2-patched","s2w3-stock"]:
    s = json.loads((R/arm/"summary.json").read_text())
    print(" ", arm, count(R/arm, s["t0_mono"], s["t1_mono"]), " whole unit:", count(R/arm))
L = Path("/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/qmemman/lab")
print("nested lab (whole unit journal): balances, too_small, below")
for arm in ["w1","w2","w3","c1","c2","c3"]:
    if (L/arm/"journal-unit.txt").exists():
        s = json.loads((L/arm/"summary.json").read_text())
        print(" ", arm, count(L/arm, s["t0_mono"], s["t1_mono"]))
