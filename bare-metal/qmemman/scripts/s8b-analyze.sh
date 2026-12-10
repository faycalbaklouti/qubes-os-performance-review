#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
cd $R
: already fetched
: phaseC.log fetched
cat runs/phaseC.log
for a in s8b-stock s8b-patched; do python3 kit2/scenan.py runs/$a > runs/$a/scenan.out 2>&1; echo "$a scenan rc=$?"; done
: checks done
python3 - <<'EOF'
import json, re
from pathlib import Path
R = Path("/srv/qubes-lab/runs/perf2-bm-20261210/qmemman/runs")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+)")
for n in ["s8b-stock", "s8b-patched", "s8-patched"]:
    s = json.loads((R/n/"scen-summary.json").read_text())
    print("=====", n, "too_small", len([e for e in s["errors"] if "too small" in e[1]]), "other", [e for e in s["errors"] if "too small" not in e[1]][:3])
    for k in ["before", "writer", "after", "writer_output"]: print(" ", k, s[k])
    d = R/n; mk = {m[1]: float(m[2]) for m in (MRE.match(l) for l in (d/"scen.log").read_text().splitlines()) if m}
    a, b = mk["writer_begin"], mk["writer_end"]
    names = {l.split()[1]: l.split()[0] for l in (d/"pre-xl-list.txt").read_text().splitlines()[1:] if len(l.split()) > 1}
    c = {}
    for l in (d/"rec.txt").read_text().splitlines():
        p = l.split()
        if len(p) > 3 and p[0] == "E" and a <= float(p[1]) < b and p[2].endswith("/memory/meminfo"):
            k = names.get(p[2].split("/")[3], p[2].split("/")[3]); c[k] = c.get(k, 0) + 1
    print("  reports in writer window by domain:", c)
EOF
