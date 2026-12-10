#!/usr/bin/env python3
"""perf2bm: per scenario run, list SSH logins and cron/anacron activity inside the run, check scenario 4's
postponement (release vs previous balance + 5 s), and print scenario 7's disposable-use timing.
Usage: scen-checks.py RUNSDIR RUN..."""
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+) wall=([\d.]+) ?(.*)$")
base = Path(sys.argv[1])
for name in sys.argv[2:]:
    d = base / name
    log = (d / "scen.log").read_text(errors="replace").splitlines()
    marks = {m[1]: float(m[2]) for m in (MRE.match(l) for l in log) if m}
    a, b = marks["armed"], marks["action_end"]
    ssh, cron = [], []
    for l in (d / "journal-all.txt").read_text(errors="replace").splitlines():
        m = JRE.match(l)
        if not m or not a <= float(m[1]) <= b:
            continue
        ident = m[3].strip()
        if ident.startswith("sshd") and "Accepted" in m[5]:
            ssh.append(round(float(m[1]) - a, 1))
        if ident in ("CROND", "anacron", "run-parts") and ("CMD (" in m[5] or "Job" in m[5] or "starting" in m[5]):
            cron.append("%.1f %s" % (float(m[1]) - a, m[5][:70]))
    print("== %s: ssh logins at armed+%s s; cron: %s" % (name, ssh, cron[:6]))
    if name.startswith("s7"):
        for i, l in enumerate(log):
            if l.startswith("MARK use_end"):
                print("   use_end:", l[l.find("mono"):][:60], "|", log[i + 1][:60] if i + 1 < len(log) else "")
    if name.startswith("s4"):
        bal = [float(m[1]) for m in (JRE.match(l) for l in (d / "journal-unit.txt").read_text(errors="replace").splitlines())
               if m and m[5].startswith("stat: xenfree=")]
        rel = [float(l.split()[1]) for l in (d / "rec.txt").read_text().splitlines() if l.startswith("E ") and " @releaseDomain " in l]
        for i in (1, 2, 3):
            s0, h = marks["shutdown_begin_%d" % i], marks["halted_%d" % i]
            r = [t for t in rel if s0 <= t <= h + 5]
            if not r:
                continue
            t_rel = r[-1]
            prev = max((t for t in bal if t < t_rel), default=None)
            nxt = min((t for t in bal if t >= t_rel), default=None)
            print("   shutdown %d: previous balance %.2f s before release, next balance %.2f s after it, previous + 5 s = %.2f s after release"
                  % (i, t_rel - prev, nxt - t_rel, prev + 5 - t_rel))
