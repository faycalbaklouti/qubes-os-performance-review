# qmemman-fix: systemstate.py + qmemmand.py variants compared by the replays (exported from git refs).
#   base   : upstream main 73933dd
#   fixA   : base + significance test without the rounding residual only
#   v1     : first version of the patch (be9ed466, tag qmemman-fix-v1)
#   final  : the patch after both reviews (perf/qmemman-churn)
#   series : final + dom0-mgmt 0001-0003 ported (perf/qmemman-series)
import os
import subprocess
import sys

REPO, OUT = sys.argv[1], sys.argv[2]


def show(ref, path):
    return subprocess.check_output(["git", "-C", REPO, "show", "%s:%s" % (ref, path)], text=True)


OLD_TERM = "            total_mem_transfer + abs(xenfree - XEN_FREE_MEM_LEFT)\n"
NEW_TERM = "            total_mem_transfer + abs(total_mem_change)\n"
base = show("origin/main", "qubes/qmemman/systemstate.py")
fixA = base.replace(
    "            total_mem_transfer += abs(mem_change)\n",
    "            total_mem_transfer += abs(mem_change)\n            total_mem_change += mem_change\n",
).replace("        total_mem_transfer = 0\n", "        total_mem_transfer = 0\n        total_mem_change = 0\n", 1).replace(OLD_TERM, NEW_TERM)
assert fixA.count("total_mem_change") == 3
variants = {"base": (base, "origin/main"), "fixA": (fixA, "origin/main")}
for name, ref in (("v1", "qmemman-fix-v1"), ("final", "perf/qmemman-churn"), ("series", "perf/qmemman-series")):
    variants[name] = (show(ref, "qubes/qmemman/systemstate.py"), ref)
for name, (ss, ref) in variants.items():
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "systemstate.py"), "w").write(ss)
    open(os.path.join(d, "qmemmand.py"), "w").write(show(ref, "qubes/tools/qmemmand.py"))
    print(name, ref)
