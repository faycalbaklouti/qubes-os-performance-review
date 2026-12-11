#!/usr/bin/python3
"""perf2bm recorder (dom0, read-only): perf2b2 rec.py (482f6626) + X/D lines.

Logs every xenstore event under /local/domain/<domid>/memory of every domain
(domains that appear later are added on @introduceDomain), the
@introduceDomain/@releaseDomain events, and samples every domain's current
allocation (mem_kb) every SAMPLE_S seconds. Times are time.monotonic(), the
clock journald prints with -o short-monotonic.
Usage: rec.py OUT SAMPLE_S
  E <mono> <path> <value>     xenstore event (value read right after it)
  S <mono> <domid>=<mem_kb>.. allocation sample
  W <mono> <domid>            watch added for a domain
  X <mono> free_kb=.. wall=.. Xen free memory (physinfo, KiB) once a second
  D <mono> memavail_kb=.. pswpin=.. pswpout=..  dom0 /proc/meminfo + /proc/vmstat
"""
import sys
import threading
import time

import xen.lowlevel.xc  # pylint: disable=import-error
import xen.lowlevel.xs  # pylint: disable=import-error


def dom0_stats():
    with open("/proc/meminfo") as f:
        mi = dict(l.split(":", 1) for l in f)
    with open("/proc/vmstat") as f:
        vm = dict(l.split() for l in f)
    return "memavail_kb=%s pswpin=%s pswpout=%s" % (
        mi["MemAvailable"].split()[0], vm["pswpin"], vm["pswpout"])


def main():
    out_path, sample_s = sys.argv[1], float(sys.argv[2])
    out = open(out_path, "w", buffering=1, encoding="ascii")
    lock = threading.Lock()

    def emit(line):
        with lock:
            out.write(line + "\n")

    xs = xen.lowlevel.xs.xs()
    xc = xen.lowlevel.xc.xc()
    watched = set()

    def add_new_domains():
        for dom in xc.domain_getinfo():
            domid = str(dom["domid"])
            if domid not in watched and not dom["dying"]:
                xs.watch("/local/domain/%s/memory" % domid, "m" + domid)
                watched.add(domid)
                emit("W %.6f %s" % (time.monotonic(), domid))

    emit("# start mono=%.6f wall=%.6f sample_s=%s"
         % (time.monotonic(), time.time(), sample_s))
    add_new_domains()
    xs.watch("@introduceDomain", "intro")
    xs.watch("@releaseDomain", "release")

    if sample_s > 0:
        def sampler():
            sxc = xen.lowlevel.xc.xc()
            while True:
                now = time.monotonic()
                doms = sxc.domain_getinfo()
                emit("S %.6f %s" % (now, " ".join(
                    "%d=%d" % (d["domid"], d["mem_kb"]) for d in doms)))
                emit("X %.6f free_kb=%d wall=%.3f" % (
                    now, sxc.physinfo()["free_memory"], time.time()))
                emit("D %.6f %s" % (now, dom0_stats()))
                time.sleep(sample_s)
        threading.Thread(target=sampler, daemon=True).start()

    while True:
        path, _token = xs.read_watch()
        now = time.monotonic()
        if path.startswith("@"):
            emit("E %.6f %s -" % (now, path))
            if path == "@introduceDomain":
                add_new_domains()
            continue
        value = xs.read("", path)
        emit("E %.6f %s %s" % (
            now, path, value.decode() if value is not None else "None"))


main()
