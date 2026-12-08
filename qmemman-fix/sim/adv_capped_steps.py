# qmemman-fix round 3, MODEL: Gemini round-2 case "capped_target_under_prefmax_10steps", rebuilt
# with Fable's round-2 harness (real SystemState / XSWatcher / timer code, fake Xen and clock).
# 32 GiB, dom0 + two uncapped qubes (1: 300 MiB used, 2: 2500 MiB used) + qube 3 (maxmem
# 4000 MiB) whose target is already its maxmem while its pref_mem is still below it. Qube 3
# steps its reported usage by +305 MiB at 10 Hz from 305 to 3050 MiB.
# run as: QTREE=<tree> python3 adv_capped_steps.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "../../verify-qmemman-fix-fable-r2/adv"))
from r2common import *  # noqa: E402,F403  pylint: disable=wildcard-import,wrong-import-position

w = World(32768)
for d, mx in (("0", 4096), ("1", 32000), ("2", 32000), ("3", 4000)):
    w.xen.add_domain(d, 1000 * MB, mx * MB)
w.domlist()
for d, u in (("0", 1000), ("1", 300), ("2", 2500), ("3", 305)):
    w.meminfo(d, u)
w.run_timers(w.now + 30)
d3 = w.ss.dom_dict["3"]
start_t = {d: w.ss.dom_dict[d].last_target // MB for d in ("1", "2")}
w.applied = w.memsets = w.gross = w.timer_runs = 0
used = 305
while used + 305 <= 3050:
    used += 305
    w.meminfo("3", used)
    w.run_timers(w.now + 0.1)
in_window = w.applied
gross_window = w.gross
w.run_timers(w.now + 10)
end_t = {d: w.ss.dom_dict[d].last_target // MB for d in ("1", "2")}
print("%-10s 9 steps in 0.9 s: applied balances during the steps %d (+%d by the timer afterwards) | "
      "gross target change during the steps %5.1f GiB | qube 3 target %d MiB (maxmem %d) | "
      "qube 1 target %d -> %d MiB, qube 2 %d -> %d MiB" % (
          os.path.basename(TREE), in_window, w.applied - in_window, gross_window / 1024**3,
          d3.last_target // MB, d3.mem_max // MB, start_t["1"], end_t["1"], start_t["2"], end_t["2"]))
