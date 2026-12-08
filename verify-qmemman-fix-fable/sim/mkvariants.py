# qmemman-fix: build the systemstate.py variants compared by the replays (not committed anywhere).
#   base  : upstream main 73933dd
#   fixA  : base + significance test without the rounding residual (part 1 of the patch)
#   rl    : patch with the old abs(xenfree - XEN_FREE_MEM_LEFT) term (rate limit + avail file only)
#   full  : the patch (fixA + rate limit + avail file)
#   skip0001 : base + dom0-mgmt patch 0001 (skip unchanged targets), for reference
import os
import subprocess
import sys

REPO = sys.argv[1]
OUT = sys.argv[2]
PATCHED = sys.argv[3]          # directory with patched systemstate.py + qmemmand.py
base = subprocess.check_output(["git", "-C", REPO, "show", "origin/main:qubes/qmemman/systemstate.py"], text=True)
base_qmd = subprocess.check_output(["git", "-C", REPO, "show", "origin/main:qubes/tools/qmemmand.py"], text=True)
full = open(os.path.join(PATCHED, "systemstate.py")).read()
full_qmd = open(os.path.join(PATCHED, "qmemmand.py")).read()

OLD_TERM = "            total_mem_transfer + abs(xenfree - XEN_FREE_MEM_LEFT)\n"
NEW_TERM = "            total_mem_transfer + abs(total_mem_change)\n"
assert OLD_TERM in base and NEW_TERM in full

fixA = base.replace(
    "            total_mem_transfer += abs(mem_change)\n",
    "            total_mem_transfer += abs(mem_change)\n            total_mem_change += mem_change\n",
).replace("        total_mem_transfer = 0\n", "        total_mem_transfer = 0\n        total_mem_change = 0\n", 1).replace(OLD_TERM, NEW_TERM)
assert fixA.count("total_mem_change") == 3

rl = full.replace(NEW_TERM, OLD_TERM)

skip = base.replace(
    "            if dom.paused:\n                continue\n            self.mem_set(domid, mem)\n",
    "            if dom.paused:\n                continue\n            if mem == dom.last_target:\n                continue\n"
    "            self.mem_set(domid, mem)\n",
)
assert skip != base

for name, ss, qmd in (("base", base, base_qmd), ("fixA", fixA, base_qmd), ("rl", rl, full_qmd),
                      ("full", full, full_qmd), ("skip0001", skip, base_qmd)):
    d = os.path.join(OUT, name)
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "systemstate.py"), "w").write(ss)
    open(os.path.join(d, "qmemmand.py"), "w").write(qmd)
    print(name, len(ss))
