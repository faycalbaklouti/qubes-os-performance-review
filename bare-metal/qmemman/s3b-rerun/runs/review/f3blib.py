#!/usr/bin/env python3
import bisect
import re
from pathlib import Path

RUNS = ["s3brD-1-stock", "s3brD-2-patched", "s3brD-3-fix",
        "s3br1-1-stock", "s3br1-2-patched", "s3br1-3-fix", "s3br1-4-patched", "s3br1-5-fix", "s3br1-6-stock",
        "s3br2-1-fix", "s3br2-2-stock", "s3br2-3-patched", "s3br2-4-stock", "s3br2-5-patched", "s3br2-6-fix",
        "s3br3-1-stock", "s3br3-2-patched", "s3br3-3-fix", "s3br3-4-patched", "s3br3-5-fix", "s3br3-6-stock",
        "s3br4-1-fix", "s3br4-2-stock", "s3br4-3-patched", "s3br4-4-stock", "s3br4-5-patched", "s3br4-6-fix"]
ARMS = ("stock", "patched", "fix")
MIB = 1024 * 1024
CAP_KIB = 1500 * 1024
RAISE_KIB = 8000 * 1024

J_RE = re.compile(r"^\[\s*(\d+\.\d+)\] \S+ ([^:\[]+)(?:\[\d+\])?: (.*)$")
M_RE = re.compile(r"^MARK (\S+) mono=(\d+\.\d+) wall=(\d+\.\d+) ?(.*)$")


def series_of(run):
    return run[4:].split("-")[0]


def position_of(run):
    return int(run.split("-")[1])


def arm_of(run):
    return run.rsplit("-", 1)[1]


def mode_of(run):
    return "start"


def load(rundir):
    d = Path(rundir)
    marks = {}
    head = []
    for line in (d / "scen.log").read_text(errors="replace").splitlines():
        m = M_RE.match(line)
        if m:
            marks[m.group(1)] = {"mono": float(m.group(2)), "wall": float(m.group(3)),
                                 "kv": dict(re.findall(r"(\w[\w-]*)=(\S+)", m.group(4)))}
        else:
            head.append(line)
    names = {}
    for line in (d / "pre-xl-list.txt").read_text().splitlines()[1:]:
        f = line.split()
        if len(f) >= 2:
            names[f[1]] = "dom0" if f[0] == "Domain-0" else f[0].replace("perf2bm-qm-", "")
    samples, xfree, meminfo, targets, hotplug = [], [], [], [], []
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
            m = re.match(r"^/local/domain/(\d+)/memory/(meminfo|target|hotplug-max)$", f[2])
            if m and f[3].isdigit():
                {"meminfo": meminfo, "target": targets, "hotplug-max": hotplug}[m.group(2)].append(
                    (float(f[1]), m.group(1), int(f[3])))
    journal = []
    for line in (d / "journal-unit.txt").read_text(errors="replace").splitlines():
        m = J_RE.match(line)
        if m:
            journal.append((float(m.group(1)), m.group(2).strip(), m.group(3)))
    grower = next(k for k, v in names.items() if v == "g")
    return {"name": d.name, "marks": marks, "head": head, "names": names, "S": samples, "X": xfree, "MI": meminfo,
            "TG": targets, "HP": hotplug, "J": journal, "rec_start": rec_start, "grower": grower}


def repeats(run):
    out = []
    i = 1
    mk = run["marks"]
    none = {"kv": {}, "mono": None, "wall": None}
    while "grow_begin_%d" % i in mk and "grow_end_%d" % i in mk:
        out.append({"i": i, "begin": mk["grow_begin_%d" % i]["mono"], "raise": mk["raise_%d" % i]["mono"],
                    "end": mk["grow_end_%d" % i]["mono"], "end_kv": mk["grow_end_%d" % i]["kv"],
                    "pre_kv": mk["pre_%d" % i]["kv"], "raise_kv": mk["raise_%d" % i]["kv"],
                    "started_kv": mk["started_%d" % i]["kv"], "begin_wall": mk["grow_begin_%d" % i]["wall"],
                    "raise_wall": mk["raise_%d" % i]["wall"],
                    "pre_wall": mk["pre_%d" % i]["wall"], "end_wall": mk["grow_end_%d" % i]["wall"],
                    "settled_kv": mk.get("settled_%d" % i, none)["kv"], "settled": "settled_%d" % i in mk,
                    "settle_timeout": "settle_timeout_%d" % i in mk,
                    "start_kv": mk.get("start_state_%d" % i, none)["kv"], "ready_kv": mk.get("guest_ready_%d" % i, none)["kv"],
                    "reset_kv": mk.get("swapreset_%d" % i, none)["kv"], "reset_mono": mk.get("swapreset_%d" % i, none)["mono"],
                    "reset_wall": mk.get("swapreset_%d" % i, none)["wall"],
                    "down_kv": mk.get("use_down_%d" % i, none)["kv"], "gate_kv": mk.get("gate_wait_%d" % i, none)["kv"],
                    "has_gate": "gate_wait_%d" % i in mk, "cap_mono": mk.get("cap_%d" % i, none)["mono"]})
        i += 1
    return out


class LastValueAtOrBefore:
    def __init__(self, pairs):
        self.t = [p[0] for p in pairs]
        self.v = [p[1] for p in pairs]

    def at(self, t, default=None):
        j = bisect.bisect_right(self.t, t) - 1
        return self.v[j] if j >= 0 else default


def by_dom(events):
    out = {}
    for t, dom, kb in events:
        out.setdefault(dom, []).append((t, kb))
    return {dom: LastValueAtOrBefore(v) for dom, v in out.items()}
