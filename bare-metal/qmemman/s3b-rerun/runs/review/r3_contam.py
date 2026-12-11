#!/usr/bin/env python3
import re
import sys
import tarfile
import hashlib
from pathlib import Path

from f3blib import RUNS, load, repeats, series_of

runs_dir = Path(sys.argv[1])
J = re.compile(r"^\[\s*(\d+\.\d+)\] (\S+) ([^:\[]+)(?:\[(\d+)\])?: (.*)$")
QUIET = ("qmemman.", "qmemman")


def prog_of(tag):
    return tag.strip()


total_window = {}
total_run = {}
examples = {}
per_run = []
for name in RUNS:
    run = load(runs_dir / name)
    reps = repeats(run)
    windows = [(rp["i"], rp["raise"], rp["end"] + 10.0) for rp in reps]
    armed = run["marks"]["armed"]["mono"]
    end = run["marks"]["action_end"]["mono"]
    inside = {}
    whole = {}
    hits = []
    for line in (runs_dir / name / "journal-all.txt").read_text(errors="replace").splitlines():
        m = J.match(line)
        if not m:
            continue
        t, prog, msg = float(m.group(1)), prog_of(m.group(3)), m.group(5)
        if prog.startswith(QUIET):
            continue
        if not armed <= t <= end:
            continue
        whole[prog] = whole.get(prog, 0) + 1
        w = next((w for w in windows if w[1] <= t <= w[2]), None)
        if w:
            inside[prog] = inside.get(prog, 0) + 1
            hits.append((w[0], round(t - w[1], 2), prog, msg[:150]))
    for k, v in inside.items():
        total_window[k] = total_window.get(k, 0) + v
    for k, v in whole.items():
        total_run[k] = total_run.get(k, 0) + v
    per_run.append((name, len(reps), sum(inside.values()), sum(whole.values()), inside, hits))

print("== journal lines of dom0 that are not from the memory daemon, inside scored windows (raise to 10 s after the growth ends)")
for name, k, n_in, n_all, inside, hits in per_run:
    print("%-16s repeats %d | inside scored windows: %d lines %s | in the whole run: %d" % (name, k, n_in, inside or "", n_all))
    for rep, rel, prog, msg in hits[:40]:
        print("     r%d +%.2f s %s: %s" % (rep, rel, prog, msg))
print("\ntotals inside scored windows by program: %s" % dict(sorted(total_window.items(), key=lambda kv: -kv[1])))
print("totals over whole runs by program: %s" % dict(sorted(total_run.items(), key=lambda kv: -kv[1])))

print("\n== the session extract (dom0 qrexec, cron, ssh lines of the last 4 hours)")
ext = (runs_dir / "guest-s3br" / "dom0-qrexec-cron-ssh-last-4h.txt").read_text(errors="replace").splitlines()
kinds = {}
for line in ext:
    key = "NotifyUpdates" if "NotifyUpdates" in line else ("ssh accepted" if "Accepted" in line else ("cron" if "CROND" in line or "crond" in line or "anacron" in line or "run-parts" in line
          else ("qrexec" if "qrexec" in line else "other")))
    kinds[key] = kinds.get(key, 0) + 1
print("lines %d: %s" % (len(ext), kinds))
acc = [l for l in ext if "Accepted" in l]
print("ssh logins accepted: %d | sources: %s" % (len(acc), sorted({re.search(r"from (\S+)", l).group(1) for l in acc if re.search(r"from (\S+)", l)})))
print("users: %s | key fingerprints: %s" % (sorted({re.search(r"for (\S+) from", l).group(1) for l in acc if re.search(r"for (\S+) from", l)}),
                                             sorted({re.search(r"(SHA256:\S+)", l).group(1)[:20] for l in acc if re.search(r"SHA256:\S+", l)})))
for l in ext[:3] + ext[-2:]:
    print("   " + l[:170])
qr = [l for l in ext if "qrexec" in l and "Accepted" not in l]
svc = {}
for l in qr:
    m = re.search(r"(qubes\.[A-Za-z0-9_.+-]+)", l)
    svc[m.group(1) if m else "?"] = svc.get(m.group(1) if m else "?", 0) + 1
print("qrexec services named: %s" % dict(sorted(svc.items(), key=lambda kv: -kv[1])))
src = {}
for l in qr:
    m = re.search(r"qubes\.[A-Za-z0-9_.+-]+: (\S+) -> (\S+)", l) or re.search(r"(\S+) -> (\S+)", l)
    key = "%s -> %s" % (m.group(1), m.group(2)) if m else "?"
    src[key] = src.get(key, 0) + 1
print("qrexec directions: %s" % dict(sorted(src.items(), key=lambda kv: -kv[1])[:12]))

print("\n== guest timers")
for f in sorted((runs_dir / "guest-s3br").glob("*-timers.txt")):
    t = f.read_text(errors="replace")
    inactive = [l.split()[-2:] for l in t.splitlines() if l.strip().startswith("-") and ("qubes-update-check" in l or "systemd-tmpfiles-clean" in l)]
    print("%s: update-check and tmpfiles-clean timers not scheduled: %d of 2 | journal of the two services: %s" % (
        f.name.replace("-timers.txt", ""), len(inactive), "no entries" if "-- No entries --" in t else t.split("timers listed.")[-1].strip()[:200]))

print("\n== final dom0 tgz")
tgz = runs_dir.parent / "final" / "dom0-perf2bm-s3br-final.tgz"
h = hashlib.sha256(tgz.read_bytes()).hexdigest()
print("sha256 %s size %d" % (h, tgz.stat().st_size))
with tarfile.open(tgz) as tf:
    names = tf.getnames()
    print("members %d | top: %s" % (len(names), sorted({n.split("/")[1] if n.count("/") else n for n in names})[:30]))
    for want in ("overlay/qubes/qmemman/systemstate.py", "overlay-fix/qubes/qmemman/systemstate.py", "overlay/qubes/tools/qmemmand.py",
                 "overlay-fix/qubes/tools/qmemmand.py", "overlay/SOURCE", "overlay-fix/SOURCE", "bin/arm.sh", "bin/act_s3br.py", "bin/swapreset.sh"):
        m = next((n for n in names if n.endswith(want)), None)
        if m is None:
            print("   %s: not in the archive" % want)
            continue
        data = tf.extractfile(m).read()
        print("   %s: sha256 %s%s" % (m, hashlib.sha256(data).hexdigest()[:16], (" | " + data.decode(errors="replace").strip()[:230]) if want.endswith("SOURCE") else ""))
    ovl = [n for n in names if "/overlay-fix/" in n and n.endswith(".py")]
    print("   overlay-fix python files in the archive: %d; overlay: %d" % (len(ovl), len([n for n in names if "/overlay/" in n and n.endswith(".py")])))
