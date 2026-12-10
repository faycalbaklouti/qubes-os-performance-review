#!/usr/bin/env python3
"""Reviewer's own parsers for the scenario 3 runs. Written from the raw file formats, not from kit2/s3an.py."""
import bisect
import re
from pathlib import Path

RUNS = ["s3A-1-stock", "s3A-2-patched", "s3A-3-stock", "s3A-4-patched",
        "s3A2-1-patched", "s3A2-2-stock", "s3A2-3-patched", "s3A2-4-stock",
        "s3B-1-stock", "s3B-2-patched", "s3B-3-stock", "s3B-4-patched",
        "s3C-1-stock", "s3C-2-patched", "s3C-3-stock", "s3C-4-patched"]
MIB = 1024 * 1024

J_RE = re.compile(r"^\[\s*(\d+\.\d+)\] \S+ ([^:\[]+)(?:\[\d+\])?: (.*)$")
M_RE = re.compile(r"^MARK (\S+) mono=(\d+\.\d+) wall=(\d+\.\d+) ?(.*)$")


def series_of(run):
    return run[2:].split("-")[0]


def level_of(run):
    return series_of(run)[0]


def arm_of(run):
    return run.rsplit("-", 1)[1]


def load(rundir):
    d = Path(rundir)
    marks = {}
    for line in (d / "scen.log").read_text(errors="replace").splitlines():
        m = M_RE.match(line)
        if m:
            marks[m.group(1)] = {"mono": float(m.group(2)), "wall": float(m.group(3)),
                                 "kv": dict(re.findall(r"(\w+)=(\S+)", m.group(4)))}
    names = {}
    for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]:
        f = line.split()
        if len(f) >= 2:
            names[f[1]] = "dom0" if f[0] == "Domain-0" else f[0].replace("perf2bm-qm-", "")
    samples, xfree, meminfo, targets = [], [], [], []
    rec_start = None
    for line in (d / "rec.txt").read_text(errors="replace").splitlines():
        f = line.split()
        if not f:
            continue
        kind = f[0]
        if kind == "#":
            m = re.search(r"mono=([\d.]+) wall=([\d.]+)", line)
            if m:
                rec_start = (float(m.group(1)), float(m.group(2)))
        elif kind == "S":
            samples.append((float(f[1]), {a: int(b) for a, b in (x.split("=") for x in f[2:])}))
        elif kind == "X":
            xfree.append((float(f[1]), int(f[2].split("=")[1])))
        elif kind == "E" and len(f) >= 4:
            m = re.match(r"^/local/domain/(\d+)/memory/(meminfo|target)$", f[2])
            if m and f[3].isdigit():
                (meminfo if m.group(2) == "meminfo" else targets).append((float(f[1]), m.group(1), int(f[3])))
    journal = []
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = J_RE.match(line)
        if m:
            journal.append((float(m.group(1)), m.group(2).strip(), m.group(3)))
    grower = next(k for k, v in names.items() if v == "g")
    return {"name": d.name, "marks": marks, "names": names, "S": samples, "X": xfree, "MI": meminfo, "TG": targets,
            "J": journal, "rec_start": rec_start, "grower": grower}


def repeats(run):
    out = []
    i = 1
    while "grow_begin_%d" % i in run["marks"] and "grow_end_%d" % i in run["marks"]:
        out.append((i, run["marks"]["grow_begin_%d" % i]["mono"], run["marks"]["grow_end_%d" % i]["mono"],
                    run["marks"]["grow_end_%d" % i]["kv"]))
        i += 1
    return out


class LastValueAtOrBefore:
    def __init__(self, pairs):
        self.t = [p[0] for p in pairs]
        self.v = [p[1] for p in pairs]

    def at(self, t, default=None):
        j = bisect.bisect_right(self.t, t) - 1
        return self.v[j] if j >= 0 else default

    def index(self, t):
        return bisect.bisect_right(self.t, t) - 1


def meminfo_by_dom(run):
    by = {}
    for t, dom, kb in run["MI"]:
        by.setdefault(dom, []).append((t, kb))
    return {dom: LastValueAtOrBefore(v) for dom, v in by.items()}
