verify-qmemman-fix-fable-r2 (round-2 adversarial verification of notes/qmemman-fix.md, 2026-12-08)
Report: ../notes/verify-qmemman-fix-fable-r2.md
Trees used (were in /dev/shm, removed afterwards; recreate with
  git -C ../qmemman-fix/qubes-core-admin archive <ref> qubes | tar -x -C <dir>):
  base=73933dd1  v1=be9ed466  final=485de597  series=b1808ca3  final43=a80f6abb  series43=48c2a383
  clamp = final + results/clamp-experiment.diff (my experiment, not reviewed)
percommit.sh   per-commit pre/post pytest on fresh GitHub clones with the series applied by git am (expects them in /dev/shm/fable-r2-qmm/up-<branch>)
adv/           run as: QTREE=<tree> python3 adv_X.py [args]
  adv_a/b/c/e/f + adv_common.py : round-1 scripts (copied unchanged)
  r2common.py      real SystemState + XSWatcher + QMemmanReqHandler + timer functions, fake Xen/xenstore/clock
  adv_g_counter.py <none|counter|osc-only|counter+osc|toggle|sawtooth> [seed]   bypass abuse
  adv_h_unknown.py flag / unknown-domain / failed-start paths
  adv_i_avail_lag.py avail file with balloons that lag
  adv_j_serve.py   serve_forever vs serve_requests
  adv_k_misc.py    first mem_set skipped (series commit 2); huge meminfo number (existing upstream behaviour)
results/       outputs of all of the above; mystress-r2.txt = my round-1 growth cases on base/v1(full)/final/series;
               starvation-r2harness.txt, replay11121-rerun.txt, replay_rh-rerun.txt, stress-rerun.txt = implementer scripts re-run by me
trees/         small archives of qmemman files only (used for reading)
