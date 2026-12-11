# Scenario 3b rerun: runbook (the plan as prepared)

As run on 2026-12-10/11, see `RESULTS.md`: arm `fix` came from `pr1006-split/overlay-fix-v3` (commit 3 v3,
9371b20a), a wait until the start-state gate's bound was added before series 3, series 3 and 4 are the primary set,
and the realistic variant was not run. The PR's head (8b194aea) has the rule in a later form, v4 (6a40b542), which
did not run on the host.

Three arms on the bare-metal host: `stock` (qubes-core-dom0 4.3.53), `patched` (PR #1006 as reviewed, the first 3b
run's overlay) and `fix` (the PR plus commit 3, 2ca9c03f, from `pr1006-split/overlay-fix/patched`). Everything runs
from AWS in `./s3b-rerun/` (`RR` below). The dom0 work directory is
`/root/perf2bm-s3br`. Nothing in `qmemman/s3b/` is used for writing.

What changed against the first 3b kit:
- `kit/swapreset.sh` (new, in the grower): empties the swap by turning each active device off and on again with its
  priority. `kit/act_s3br.py` runs it before every repeat, once the grower's reported use is back under 1200 MiB, and
  again after the last repeat. It records the start state of every repeat in a `start_state_N` mark: reported use,
  used swap and MemAvailable (from `grow3gw.py`'s ready line) and the headroom below the old 1500 MiB maximum.
- `kit/arm.sh`: kind `fix` runs `$Q/overlay-fix`. Unknown kinds and missing overlays stop the arm (the old script ran
  stock for any unknown kind). `kit/scen.sh` restores stock and stops the run if the arm does not start, and records
  the overlays' sha256 in every run's `scen.log`.
- `kit/build-overlays.sh` and `scripts/push-overlays.sh` (new): the overlay step is separate from the setup and can
  be repeated. `push-overlays.sh --check` only runs the AWS-side checks.
- `kit/setup-s3br.sh`: no overlay; stops the guests' `qubes-update-check.timer` and `systemd-tmpfiles-clean.timer`
  right after boot (both fired inside the first run), and empties the grower's swap once.
- `ana/s3rban.py` (new): three arms, the validity rule, statistics over runs (exact permutation tests on run means).

Which repeats count (fixed now, before any rerun data): headroom below the old maximum (1500 MiB minus the reported use)
within 660-714 MiB (the reference, the first run's first six repeats, had 685-689 MiB), used swap at most 100 MiB (the
reference had 69-97 MiB), and the target settled at the cap. Emptying the swap moves the reference's 69-97 MiB of swap
into RAM, so MemAvailable at the start will be about that much lower than the reference's 737-764 MiB; it is recorded,
not used in the rule.

## Go sequence (after the host is restored and the blkback tests are finished)

| step | command (on AWS, as ubuntu) | takes |
|---|---|---|
| 0 | `bash $RR/scripts/push-overlays.sh --check` (AWS only: fix files against SHA256SUMS and FACTS.md, patched files against the first run's sums) | seconds |
| 1 | `$RR/bin/d0run s3br-00-precheck < $RR/scripts/s3br-00-precheck-d0.sh`; stop unless only dom0 runs, the stock daemon and files are intact, nothing newer, no `/root/perf2bm-s3br` | 1 min |
| 2 | `bash $RR/scripts/mk-sums.sh && bash $RR/scripts/push-kit.sh` (every file `OK`) | 10 s |
| 3 | `bash $RR/scripts/push-overlays.sh` (ends with `OVERLAYS_OK`; the import check prints `... 5 300 False` for overlay and `... 5 300 True` for overlay-fix) | 30 s |
| 4 | `$RR/bin/d0run s3br-01-setup < $RR/kit/setup-s3br.sh` (10 qubes, timers stopped, grower at about 815 MiB with empty swap, cap 1500 MiB) | 3 min |
| 5 | `$RR/bin/d0run s3br-02-launch-D < $RR/scripts/s3br-launch-D-d0.sh`, then after about 4 min `bash $RR/scripts/s3br-fetch.sh D`: all three arms start, the swap reset works (`reset_rc=0`, swap after about 0), the start states count | 5 min |
| 6 | `$RR/bin/d0run s3br-03-launch-1 < $RR/scripts/s3br-launch-1-d0.sh` (stock patched fix patched fix stock); check the end only after about 21 min, then `bash $RR/scripts/s3br-fetch.sh 1` | 22 min |
| 7 | `$RR/bin/d0run s3br-04-launch-2 < $RR/scripts/s3br-launch-2-d0.sh` (fix stock patched stock patched fix); then `bash $RR/scripts/s3br-fetch.sh 2` | 22 min |
| 8 | if time allows: `$RR/bin/d0run s3br-05-launch-R < $RR/scripts/s3br-launch-R-d0.sh` (realistic variant, stock fix fix stock); then `bash $RR/scripts/s3br-fetch.sh R` | 15 min |
| 9 | `bash $RR/scripts/s3br-end.sh` (guest logs and timer journals, final fetch, restore, receipt, freshness) | 4 min |

Series 1 and 2 give the rotation ABC BCA CAB ABC (A stock, B patched, C fix): 4 runs per arm, 4 repeats per run.
Analysis over both series: `python3 $RR/ana/s3rban.py --out $RR/runs/ana-12 $RR/runs - <the 12 run names>`.

If commit 3 changes in its review: rebuild `pr1006-split/overlay-fix` and update FACTS.md there, then repeat steps 0
and 3. The build refuses while a test daemon unit exists, so do it between series, never during one. Every run's
`scen.log` records which overlay it used.

Stop and report instead of cleaning up if: the precheck shows anything but dom0 running or a changed stock daemon;
`push-overlays.sh` prints STOP; an arm fails to start (`ARM_FAILED` in a phase log); the dry run's swap reset fails.
