#!/usr/bin/env python3
"""perf2bm scenario 3: dom0 SSH logins, cron starts and qrexec calls from the qubes (such as the guests' update check,
qubes.NotifyUpdates) in each run's journal-all.txt, from the run's start to the end of the file, and where each one
falls: before the daemon was armed, before a growth repeat, inside a repeat's scored window (start to 10 s after its
end, as in s3an.py), or after the last window. Usage: s3contam.py RUNSDIR RUN...
"""
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
MRE = re.compile(r"^MARK (\S+) mono=([\d.]+)")
LOGIN = re.compile(r"^Accepted publickey for root")
CRON = re.compile(r"^\(root\) CMD|Starting [\w.-]*cron|run-parts\(/etc/cron")
QREXEC = re.compile(r"^qrexec: ([^:]+): (\S+) -> (\S+): (allowed|denied)")


def where(t, armed, windows):
    if t < armed:
        return "%.1f s before the daemon was armed" % (armed - t)
    for i, a, b in windows:
        if a <= t < b:
            return "inside the scored window of repeat %d, %.1f s after it began" % (i, t - a)
        if t < a:
            return "%.1f s before repeat %d began" % (a - t, i)
    return "%.1f s after the last scored window" % (t - windows[-1][2])


def main():
    runs = Path(sys.argv[1])
    for name in sys.argv[2:]:
        d = runs / name
        marks = {m[1]: float(m[2]) for m in map(MRE.match, (d / "scen.log").read_text().splitlines()) if m}
        windows = []
        i = 1
        while "grow_begin_%d" % i in marks:
            windows.append((i, marks["grow_begin_%d" % i], marks["grow_end_%d" % i] + 10))
            i += 1
        armed = marks["armed"]
        hits = []
        for m in map(JRE.match, (d / "journal-all.txt").read_text(errors="replace").splitlines()):
            if not m:
                continue
            t, msg = float(m[1]), m[5]
            q = QREXEC.match(msg)
            if LOGIN.search(msg):
                label = "ssh login"
            elif CRON.search(msg):
                label = "cron"
            elif q:
                label = "qrexec %s from %s (%s)" % (q[1], q[2], q[4])
            else:
                continue
            hits.append("  %s at armed%+.1f s: %s" % (label, t - armed, where(t, armed, windows)))
        print("%s: %s" % (name, "%d event(s)" % len(hits) if hits else "none"))
        for h in hits:
            print(h)


main()
