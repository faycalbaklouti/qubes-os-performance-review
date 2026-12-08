verify-qmemman-fix-fable-r3 (round-3 adversarial verification of notes/qmemman-fix.md, 2026-12-08)
Report: ../notes/verify-qmemman-fix-fable-r3.md
Trees were in /dev/shm/fable-r3/trees and are removed; recreate with
  git -C ../qmemman-fix/qubes-core-admin archive <ref> qubes | tar -x -C <dir>
  base=origin/main (73933dd1)  r2final=qmemman-fix-r2  r3final=qmemman-fix-r3 (755bee58)  r3series=qmemman-series-r3 (94b40402)
  r3final43=qmemman-fix-r3-r4.3 (1b1112e9)  r3series43=qmemman-series-r3-r4.3 (5a7098bc)
clones/        fresh shallow GitHub clones of main and release4.3 with the series applied by git am
adv/           run as: QTREE=<tree> python3 adv_X.py [args]   (adv_a..adv_k, r2common.py: copied unchanged from round 2)
  adv_l_r3.py    <none|osc1|osc2|osc2-small|stair|counter-below|counter+osc1|toggle-huge> [seed]   ways to keep the growth bypass on
  adv_l_diag.py  same with per-domain target movement; DT=<s> sets the attackers' report interval (default 0.1)
  adv_m_r3.py    M1/M2 timer retry, M3 qmemmand restart and first mem_set, K3 400-digit meminfo and a memory request
sim/           growth_r3.py [case numbers]: 10 growth cases for the clamp / guard (implementer's simulator, variants from tags;
               needs /dev/shm/fable-r3/trees/r3series); starv_rerun.py <case>: implementer's starvation.py case by case;
               trace_raise.py <variant>: trace of the "maxmem raised at growth start" case
results/       outputs of all of the above; percommit.txt, mutation-and-c5.txt, c5-fresh-upstream.txt, r2-code-r3-tests.txt, lint.txt
No live lab test in this round (dom0 unreachable at 05:16, connection refused on dom0-ssh.sock; nothing restarted).
