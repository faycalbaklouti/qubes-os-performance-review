#!/usr/bin/env python3
"""perf2bm scenario 2: per repeat, time from i1's reported growth passing 300 MiB to its target reaching maxmem (3984 MiB)."""

import re
from pathlib import Path
R = Path("/srv/qubes-lab/runs/perf2-bm-20261210/qmemman/runs")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+)")
for run in ["s2-patched", "s2-stock"]:
    d = R/run
    mk = {m[1]: float(m[2]) for m in (MRE.match(l) for l in (d/"scen.log").read_text(errors="replace").splitlines()) if m}
    names = {l.split()[1]: l.split()[0] for l in (d/"pre-xl-list.txt").read_text().splitlines()[1:] if len(l.split()) > 1}
    dom = [k for k, x in names.items() if x == "perf2bm-qm-i1"][0]
    ev = [(float(l.split()[1]), l.split()[2].rsplit("/", 1)[1], int(l.split()[3])) for l in (d/"rec.txt").read_text().splitlines()
          if l.startswith("E ") and len(l.split()) > 3 and l.split()[2] in ("/local/domain/%s/memory/meminfo" % dom, "/local/domain/%s/memory/target" % dom) and l.split()[3].isdigit()]
    out = []
    for i in range(1, 7):
        a, b = mk["grow_begin_%d" % i], mk["grow_end_%d" % i]
        prior = [x for t, k, x in ev if k == "meminfo" and t < a]; base = prior[-1] if prior else 352 * 1024
        cross = next((t for t, k, x in ev if k == "meminfo" and a <= t <= b and x > base + 300 * 1024), None)
        top = next((t for t, k, x in ev if k == "target" and a <= t <= b and x // 1024 >= 3984 - 16), None)
        out.append("r%d: base %d MiB, growth>300MiB at +%.2f s, target>=3968 MiB at %s" % (i, base // 1024, cross - a, ("+%.2f s (%.2f s after)" % (top - a, top - cross)) if top else "never"))
    print("=====", run); print("\n".join(out))
