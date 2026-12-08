#!/usr/bin/python3
"""Summarise a vmlc run.

usage: analyze.py DIR TAG
Classifies every process seen by the /proc walker by its ancestor:
qubesd (1542263), virtxend/libxl hotplug (3376), qvm-start-daemon (2274365),
udev workers, the qvm-* client itself; everything else is 'other sessions'.
"""
import collections
import re
import sys

QUBESD, VIRTXEND, STARTDAEMON = 1542263, 3376, 2274365
d, tag = sys.argv[1], sys.argv[2]
summ = open(f"{d}/{tag}.summary").read()
poller = int(re.search(r"poller_pid=(\d+)", summ).group(1))
t0 = float(re.search(r"t0=([\d.]+)", summ).group(1))
t1 = float(re.search(r"t1=([\d.]+)", summ).group(1))
rows = []
for line in open(f"{d}/{tag}.procs"):
    head, _, cmd = line.rstrip("\n").partition(" | ")
    f = head.split()
    if len(f) < 6 or not re.match(r"^\d+\.\d+$", f[0]):
        continue
    rows.append(dict(first=float(f[0]), gone=None if f[1] == "alive" else float(f[1]),
                     dur=None if f[2] == "-" else float(f[2]), pid=int(f[3]),
                     ppid=int(f[4]), comm=" ".join(f[5:]), cmd=cmd))
bypid = {r["pid"]: r for r in rows}


def origin(r):
    seen = 0
    while seen < 60:
        if r["ppid"] == QUBESD:
            return "qubesd"
        if r["ppid"] == VIRTXEND:
            return "libxl-hotplug"
        if r["ppid"] == STARTDAEMON:
            return "qvm-start-daemon"
        if r["comm"] == "(udev-worker)":
            return "udev"
        if r["comm"].startswith("qvm-") and r["ppid"] not in bypid:
            return "client"
        if r["ppid"] == poller:
            return "poller"
        if r["ppid"] not in bypid:
            return "other"
        r = bypid[r["ppid"]]
        seen += 1
    return "other"


rows = [r for r in rows if t0 - 0.3 <= r["first"] <= t1 + 0.3]
for r in rows:
    r["origin"] = origin(r)
print(f"== {tag}: elapsed {t1 - t0:.3f}s")
print("   " + summ.strip().replace("\n", "\n   "))
cnt = collections.Counter(r["origin"] for r in rows)
print("processes by origin: " + ", ".join("%s=%d" % kv for kv in cnt.most_common()))
mine = [r for r in rows if r["origin"] in ("qubesd", "libxl-hotplug", "qvm-start-daemon", "udev", "client")]
lvm = [r for r in mine if r["comm"] == "lvm"]
lvm_by = collections.Counter()
lvm_time = collections.defaultdict(float)
for r in lvm:
    m = re.match(r"(?:\S*/)?lvm (\w+)", r["cmd"])
    sub = m.group(1) if m else "lvs?"
    lvm_by[sub] += 1
    lvm_time[sub] += r["dur"] or 0
bd = [r for r in mine if r["comm"] == "blkdiscard"]
print("lvm commands: total %d: %s" % (len(lvm), ", ".join(
    "%s=%d (sum %.2fs)" % (k, v, lvm_time[k]) for k, v in lvm_by.most_common())))
print("blkdiscard: %d (sum %.2fs)" % (len(bd), sum(r["dur"] or 0 for r in bd)))
if lvm or bd:
    s0 = min(r["first"] for r in lvm + bd)
    s1 = max((r["gone"] or r["first"]) for r in lvm + bd)
    print("storage window (first LVM start .. last LVM end): +%.3f .. +%.3f = %.3fs" % (s0 - t0, s1 - t0, s1 - s0))
ud = [r for r in rows if r["origin"] == "udev"]
print("udev-spawned processes: %d (of which udev-block-add-change/remove bash: %d, qubesdb-read: %d, dmsetup: %d)" % (
    len(ud), sum(1 for r in ud if r["comm"].startswith("udev-block")),
    sum(1 for r in ud if r["comm"] == "qubesdb-read"), sum(1 for r in ud if r["comm"] == "dmsetup")))
print("-- timeline of qubesd / libxl / start-daemon / client processes (s after t0, duration)")
for r in rows:
    if r["origin"] in ("qubesd", "libxl-hotplug", "qvm-start-daemon", "client"):
        par = bypid.get(r["ppid"])
        if par and par["comm"] == r["comm"]:
            continue
        print("  +%7.3f %8s  %-14s %-16s %s" % (r["first"] - t0, "%.3f" % r["dur"] if r["dur"] is not None else "alive",
                                              r["origin"], r["comm"][:16], r["cmd"][:120]))
qp = f"{d}/{tag}.qping"
try:
    lat = [tuple(map(float, l.split()[:2])) for l in open(qp)]
except FileNotFoundError:
    lat = []
if lat:
    lat_in = [x for x in lat if t0 <= x[0] <= t1]
    worst = sorted(lat_in, key=lambda x: -x[1])[:5]
    print("qubesd ping (admin.vm.property.Get every 20 ms): n=%d median=%.4fs max=%.3fs; worst: %s" % (
        len(lat_in), sorted(x[1] for x in lat_in)[len(lat_in) // 2] if lat_in else 0,
        max((x[1] for x in lat_in), default=0),
        ", ".join("+%.2f:%.3fs" % (t - t0, l) for t, l in worst)))
    # gaps: interval between consecutive ping starts > 0.25 s means qubesd was unresponsive
    gaps = [(lat[i][0] - t0, lat[i + 1][0] - lat[i][0]) for i in range(len(lat) - 1)
            if lat[i + 1][0] - lat[i][0] > 0.25 and t0 <= lat[i][0] <= t1]
    print("qubesd unresponsive windows >0.25s: " + (", ".join("+%.2f (%.3fs)" % g for g in gaps) or "none"))
