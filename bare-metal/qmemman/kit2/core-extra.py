#!/usr/bin/env python3
"""perf2bm core windows (review round 2): CPU time of the 10 qubes as Xen accounts it (xl list
Time(s) in the pre and post snapshots, about 270 s apart), and applied balances whose written
targets differ from the requested ones (cut short at the donor-wait limit).
Usage: core-extra.py RUNSDIR
"""
import ast
import datetime
import re
import sys
from pathlib import Path

JRE = re.compile(r"^\[\s*([\d.]+)\] (\S+) ([^\[:]+)(?:\[(\d+)\])?: (.*)$")
WINDOWS = ("s1w1-stock", "s1w2-patched", "s1w3-stock", "s2w1-stock", "s2w2-patched", "s2w3-stock")


def xl_time(path):
    out = {}
    for line in path.read_text().splitlines()[1:]:
        p = line.split()
        if len(p) >= 6:
            out[p[0]] = float(p[-1])
    return out


def stamp(path):
    s = path.read_text().strip()
    return datetime.datetime.fromisoformat(s[:26]).replace(tzinfo=datetime.timezone.utc).timestamp()


def main():
    runs = Path(sys.argv[1])
    print("## Xen CPU time between the pre and post snapshots")
    for n in WINDOWS:
        d = runs / n
        pre, post = xl_time(d / "pre-xl-list.txt"), xl_time(d / "post-xl-list.txt")
        span = stamp(d / "post-date.txt") - stamp(d / "pre-date.txt")
        q = sum(post[k] - pre[k] for k in pre if k.startswith("perf2bm-qm-"))
        print("%-13s span %.1f s: 10 qubes %.1f s (%.2f CPUs), dom0 %.1f s" % (
            n, span, q, q / span, post["Domain-0"] - pre["Domain-0"]))
    print("## applied balances in [T0, T1) whose mem-set lines differ from the requested targets")
    for n in WINDOWS:
        d = runs / n
        a, b = (float(x) for x in re.findall(r"^T[01] mono=([\d.]+)", (d / "driver.log").read_text(), re.M))
        bal, cur = [], None
        for m in map(JRE.match, (d / "journal-unit.txt").read_text(errors="replace").splitlines()):
            if not m:
                continue
            t, msg = float(m[1]), m[5]
            if msg.startswith("stat: xenfree="):
                cur = {"t": t, "req": [(k, int(v)) for k, v in ast.literal_eval(msg.split("memset_reqs=", 1)[1])], "set": []}
                bal.append(cur)
            elif msg.startswith("mem-set domain") and cur is not None:
                g = re.match(r"mem-set domain (\d+) to (-?\d+)", msg)
                cur["set"].append((g[1], int(g[2])))
            elif msg.startswith("balance_when_") or msg.startswith("do_balloon"):
                cur = None
        sel = [x for x in bal if a <= x["t"] < b]
        cut = [x for x in sel if x["set"] != x["req"]]
        print("%-13s applied %d, written as requested %d, cut short %d" % (n, len(sel), len(sel) - len(cut), len(cut)))


main()
