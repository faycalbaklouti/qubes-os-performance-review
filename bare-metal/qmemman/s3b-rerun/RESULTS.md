# Scenario 3b rerun: three arms, the grower's swap emptied before every repeat (qmemman PR #1006, bare metal)

Tier: REAL HW (bare metal, rented server; hardware in [../../README.md](../../README.md)). Run from 2026-12-10
21:54 to 2026-12-11 00:03 UTC, with no other test using the host. Qubes R4.3.2, Xen 4.19.6-7, dom0 kernel
6.18.64-1.qubes.fc41, qubes-core-dom0 4.3.53.

The kernel carried taint flags O and E (mask 12288) for the whole run. They come from the blkback tests' unsigned
out-of-tree modules, loaded at 19:53. The stock signed `xen_blkback` (sha256 413fffcd, from kernel-modules-6.18.64)
was the loaded module during this run. The host was not rebooted (up since 2026-12-10 11:31:21), so the flags stay
until the next reboot. qmemman is a userspace daemon and none of its files were touched by those tests.

## Result

With the grower's swap emptied before every repeat, the PR without the raised-maximum rule (arm B, the PR's earlier
head 221dc04d) still writes the qube's new target late, and the qube then swaps out 260-465 MiB each time. With the
rule in its v3 form (arm C) the PR could not be told from stock (arm A) on when the target lands, on the shortfall or
on the amount swapped out. The form of the rule that the PR has now (v4) did not run on the host; see "Which code
ran" below.

Primary set: series 3 and 4, 4 runs per arm, 4 repeats per run, repeats that passed the start-state gate (A 12, B 11,
C 12 of 16 each). Spreads are min / median / max over the run means; p is an exact permutation test on run means,
70 splits, so 0.029 is the smallest value 4 + 4 runs can give.

| measure (run means) | A, stock | B, PR without the rule | C, PR with the rule (v3) | B vs A | C vs A | C vs B |
|---|---|---|---|---|---|---|
| raise to the first balance that raised the target | 0.07 / 0.15 / 0.25 s | 0.31 / 0.33 / 0.35 s | 0.05 / 0.07 / 0.10 s | p = 0.029 | p = 0.14 | p = 0.029 |
| raise to the new target write | 0.39 / 0.55 / 0.65 s | 0.85 / 0.85 / 0.89 s | 0.55 / 0.58 / 0.60 s | p = 0.029 | p = 0.54 | p = 0.029 |
| time below reported use | 0 / 0.01 / 0.05 s | 0.50 / 0.54 / 0.60 s | 0 / 0 / 0 s | p = 0.029 | p = 0.43 | p = 0.029 |
| deepest shortfall | 0 / 4 / 28 MiB | 166 / 190 / 240 MiB | 0 / 0 / 0 MiB | p = 0.029 | p = 0.43 | p = 0.029 |
| the qube's swap-out | 0 / 76 / 146 MiB | 345 / 369 / 403 MiB | 52 / 79 / 98 MiB | p = 0.029 | p = 0.94 | p = 0.029 |
| counted repeats with the qube below its reported use | 2 of 12 | 11 of 11 | 0 of 12 | | | |
| the same over every repeat of series 3 and 4, gate or not | 2 of 16 | 16 of 16 | 1 of 16 | | | |
| counted repeats in which the qube swapped out anything | 5 of 12 | 11 of 11 | 10 of 12 | | | |

- B against A: the target lands about 0.3 s later (0.86 against 0.54 s, means of run means), and the qube was below its
  reported use in every counted repeat, by 106-307 MiB, swapping out 260-465 MiB per repeat. With stock it was below
  its use in 2 of 12 repeats, by at most 56 MiB.
- C against A: no difference that 4 runs per arm can show. The target write came 0.04 s later on average (0.575
  against 0.535 s; 95% interval of the difference -0.15 to +0.23 s), and swap-out was 77 against 74 MiB per repeat
  (-102 to +108 MiB). In the counted repeats C's qube was never below its reported use; stock's was twice, by 29 and
  56 MiB.
- One C repeat that the gate dropped was below its reported use, for 0.2 s by 58 MiB (s3br3-5-fix, repeat 2; its
  headroom was 659.7 MiB against the gate's 660). With every repeat of series 3 and 4 counted, the qube was below
  its use in 2 of 16 repeats with A, 16 of 16 with B and 1 of 16 with C.
- C's first balance came earlier than stock's (0.07 against 0.15 s). The rule lets the first balance after the raise
  through. Stock's daemon is applying a balance for 96% of the time, and its next one starts when the current one
  ends (`runs/review/r3_busy.out`). C's target write still came no earlier, because C waits longer for donors
  (0.43-0.54 s, median 0.52 s, against 0.32-0.53 s, median 0.37 s): it asks for more at once (5006-5477 against
  4414-5077 MiB), and the wait ran to its 0.5 s limit in 9 of 12 counted repeats (stock: 1 of 12).
- The same holds over all four series pooled (7 runs per arm with counted repeats; B against A and C against B
  p = 0.001-0.009, C against A on the target write p = 0.87, on swap-out p = 0.60) and with every repeat of series 3
  and 4 counted, gate or not (same p values as the primary set for B, C against A p = 0.09-1.0).
- A and C swapped out the same amount on average, but not in the same way. C's qube swapped out something in 10 of
  12 counted repeats (54-141 MiB), stock's in 5 of 12 (105-238 MiB). In both arms it follows the time of the target
  write: over all 32 A and C repeats of series 3 and 4, the 13 with the target written within 0.52 s swapped out at
  most 15 MiB, and the 19 with a later write swapped out 54 MiB or more. That fits the start state: the guest has
  about 610 MiB available, and at 1 GiB/s the growth uses that up in about 0.6 s. C's writes are mostly just past that
  edge (median of the counted repeats 0.58 s). Stock's are mostly before it (0.49 s), with a few much later.

Which code ran, and which code the PR has now. Arm C ran the raised-maximum rule in its v3 form (9371b20a, branch
split/pr1006-v3, overlay `systemstate.py` cf8e8a29, from `pr1006-split/overlay-fix-v3/patched`). The PR's head
(8b194aea) has the rule in a later form, v4 (6a40b542, `systemstate.py` 96b85d01), inside its second commit. v4 did
not run on the host: it was committed at 22:17 UTC, after this session had started with the v3 overlay. Arm B is the
PR's earlier head (221dc04d), which has no such rule. Both forms let a balance through when it gives a qube more than
its old maximum. On recorded states they decide the same:

- Fed the states that arm C's daemon saw in this rerun, v4's file for 4.3.53 (`pr1006-split/overlay-fix-v4`,
  44ead980) makes the decision the daemon made in 8,678 of 8,678 `do_balance()` calls, with the same request in all
  496 applied balances. Over all 27 runs v3 and v4 agree in 39,067 of 39,067 calls (`runs/review/r3_replay.out`).
- They also agree on 200,000 random states (`runs/review/r3_fuzz.out`).

That is a replay and a unit result, not a run of v4. v2 (2ca9c03f) was not run. Every run's `scen.log` records both
overlays' sha256 and their source lines.

The model behind the first 3b run said the PR leaves the qube short and stock does not. The first run showed the
target lag but could not size its cost, because the grower's swap was never emptied. This rerun shows the cost
with the planned headroom (260-465 MiB of swap-out per repeat with the PR's earlier head) and that the rule in its
v3 form brings it back to stock's level (77 against 74 MiB per repeat).

## What ran

| arm | code | source |
|---|---|---|
| A, stock | qubes-core-dom0 4.3.53 as installed | dom0 |
| B, patched | PR #1006 without the raised-maximum rule (its earlier head 221dc04d) on 4.3.53 | `qmemman/overlay-build/patched`, `systemstate.py` 5e638f38, the first 3b run's overlay |
| C, fix | the same plus the raised-maximum rule in its v3 form (9371b20a) on 4.3.53; the PR's head has the v4 form, which did not run | `pr1006-split/overlay-fix-v3/patched`, `systemstate.py` cf8e8a29 |

The setup is the first 3b run's (`../s3b/RESULTS-3b.md`) with the review round's fix to the kit:

- Ten throwaway qubes from fedora-44-xfce, as in scenario 2: the grower `g` (maxmem 8000), churn qubes `c1`-`c3`
  (used memory +85 / -85 MiB every second) and idle qubes `i2`-`i7`. The guests' `qubes-update-check.timer` and
  `systemd-tmpfiles-clean.timer` were stopped right after boot (both fired inside the first 3b run).
- The grower holds memory so that it reports about 825 MiB of use (816-839 MiB at the start of the counted repeats of
  series 3 and 4); `memory/hotplug-max` caps it at 1500 MiB before each repeat. Then the raise to 8000 MiB (the dom0
  write that main's qubesd makes on a live `qvm-prefs maxmem`) with the start of the growth (3 GiB at 1 GiB/s, held
  5 s), as in the first run.
- Before every repeat, once the grower's reported use is back under 1200 MiB, `kit/swapreset.sh` empties its swap
  (each swap device off and on again with its priority). All 96 resets of the four series worked: up to 419 MiB of
  swap emptied, 0 left after each, at most 1.3 s.
- Every repeat records its start state: reported use, used swap, MemAvailable and the headroom below the old maximum.
  A repeat counts only if that headroom is 660-714 MiB (the reference, the first run's first six repeats, had
  685-689 MiB), its used swap is at most 100 MiB and its target settled at the cap. The rule was fixed in
  `ana/s3rban.py` before the rerun's data existed. Counted repeats here started with 661-684 MiB of headroom, 0 swap,
  and 556-620 MiB of MemAvailable (lower than the reference's 737-764 MiB because its 69-97 MiB of swap now sits in
  RAM, as planned).
- All three arms' daemons ran at INFO in a transient unit, switched by `kit/arm.sh`, as before. A dry series ran one
  repeat per arm first (not pooled).

| series | runs, in order | wait before the start | UTC |
|---|---|---|---|
| D (dry) | stock, patched, fix (1 repeat each) | fixed 15 s | 22:00-22:03 |
| 1 | stock, patched, fix, patched, fix, stock | fixed 15 s | 22:05-22:24 |
| 2 | fix, stock, patched, stock, patched, fix | fixed 15 s | 22:29-22:47 |
| 3 | stock, patched, fix, patched, fix, stock | 15 s, then until the gate's bound (at most 90 s) | 22:52-23:24 |
| 4 | fix, stock, patched, stock, patched, fix | 15 s, then until the gate's bound (at most 90 s) | 23:26-23:56 |

Series 1 and 2, and series 3 and 4, each give the rotation ABC BCA CAB ABC.

Changes made during the session, each before the data it affects:

- Arm C uses the rule's v3 form instead of v2, which the runbook had planned. v4 was committed at 22:17 UTC, after
  this session had started with the overlay built from v3.
- The grower's hold was raised from 357 to 382 MiB before the dry series, and to 400 MiB before series 1, to put its
  reported use near the reference's 811-815 MiB (its idle use was higher in this boot). The gate was not changed.
- The wait before the start was added before series 3. Series 1 and 2 lost 30 of 48 repeats to the gate: after a
  repeat with swap-out the grower gives memory back over 30-50 s (guest sampler), so 15 s was too short. Series 3
  and 4 are therefore the primary set; series 1 and 2 are reported as a check.
- The realistic variant was not run; the time went to series 3 and 4.

## Start states and dropped repeats

| series | counted repeats | dropped, and why | wait before the start |
|---|---|---|---|
| 1 | 15 of 24 (5 per arm) | 9: headroom 511-651 MiB, the grower's use not yet back down | fixed |
| 2 | 3 of 24 (1 per arm) | 21: headroom 486-657 MiB, the same | fixed |
| 3 | 17 of 24 (A 7, B 6, C 4) | 7: headroom 650-659.7 MiB | median 14 s, 7 of 24 at the 90 s limit |
| 4 | 18 of 24 (A 5, B 5, C 8) | 6: headroom 654-659.7 MiB | median 14 s, 6 of 24 at the 90 s limit |

No repeat was dropped for swap or for the target not settling. In series 3 and 4 the dropped repeats reported
840-850 MiB of use, just over the gate's 840 MiB bound. meminfo-writer reports only changes larger than about 30 MiB,
so the reported value can stay stuck just over the bound while the guest is already back down; the wait then ran to
its 90 s limit. The drops are spread over the arms (series 3-4: A 4, B 5, C 4; series 1-2: 10 per arm), and every
run of series 3 and 4 kept at least 2 counted repeats. By the guest's own figures the 13 repeats dropped in series 3
and 4 started like the 35 counted ones: 573-621 MiB of MemAvailable against 556-620 MiB, and no used swap. One of
the 13 is the only C repeat of these series with a shortfall (see Result).

## Measurements (primary set: series 3 and 4)

Min / median / max over the counted repeats, then over the run means (`runs/s3rban-34.txt`).

| | A, stock | B, PR without the rule | C, PR with the rule (v3) |
|---|---|---|---|
| counted repeats (runs) | 12 (4) | 11 (4) | 12 (4) |
| raise to the first balance that raised the target, repeats | 0.005 / 0.086 / 0.454 s | 0.276 / 0.330 / 0.366 s | 0.009 / 0.075 / 0.153 s |
| raise to the new target write, repeats | 0.326 / 0.487 / 0.788 s | 0.801 / 0.866 / 0.905 s | 0.465 / 0.579 / 0.652 s |
| time below reported use, repeats | 0 / 0 / 0.1 s | 0.4 / 0.6 / 0.7 s | 0 / 0 / 0 s |
| deepest shortfall, repeats | 0 / 0 / 56 MiB | 106 / 213 / 307 MiB | 0 / 0 / 0 MiB |
| the qube's swap-out, repeats | 0 / 0 / 238 MiB | 260 / 359 / 465 MiB | 0 / 77 / 141 MiB |
| code path of that first balance | every report (stock): 12 | urgent 9, growth bypass 2 | raised maximum: 12 |

"Below reported use" means the qube's Xen allocation was under the used memory it last reported, from 0.1 s samples,
as in the first run. With the swap emptied, the reported use is memory in RAM, so here it means a real shortfall. It
misses shortfalls under about 50 MiB and ones that are over between two samples: 13 counted repeats of A and C
swapped out 54-182 MiB without ever being below their reported use. Swap-out is the more sensitive sign of the two.

How a B repeat goes (s3br4-3-patched, repeat 3, `runs/s3btrace-4-3p-r3.txt`): the qube reports 873, 960, 1086 and
1164 MiB at +0.02 to +0.33 s; the PR postpones until +0.330 s (urgent: 1.3 x 1164 MiB passes the 1500 MiB target),
asks 6146 MiB and writes 6016 MiB at +0.865 s, after 0.5 s of waiting for donors. The qube's use passed its 1484 MiB
allocation at about +0.7 s. In a C repeat (s3br4-6-fix, repeat 2) the balance runs at +0.036 s, at the first report
after the raise (raised maximum), and the target (5079 MiB) is written at +0.571 s, just before the use reaches
1484 MiB (1409 MiB reported at +0.536 s).

## Series 1 and 2, and all series pooled

Series 1 and 2 alone (3 runs per arm with counted repeats, 6 counted repeats per arm): the same pattern. Target write
(run means) A 0.49-0.74 s, B 0.82-0.86 s, C 0.57-0.60 s; below reported use in 2 of 6, 6 of 6 and 0 of 6 counted
repeats; swap-out per repeat (run means) A 3-271 MiB, B 307-344 MiB, C 55-152 MiB.

All four series pooled (7 runs per arm with counted repeats; `runs/s3rban-1234.txt`): B against A p = 0.001 for the
first balance, the target write, the deepest shortfall and swap-out, p = 0.009 for the time below use; C against B
p = 0.001 on all five; C against A p = 0.009 for the first balance (C earlier), 0.87 for the target write, 0.07 for
the time below use and the deepest shortfall (A had a few short repeats, C none), 0.60 for swap-out. With every
repeat of all four series counted, gate or not, the qube was below its reported use in 6 of 32 repeats with A, 32 of
32 with B and 4 of 32 with C.

## Contamination checks

- My SSH logins: each series' launch came 8-9 s before it started. The checks came after each series ended, except
  in series 3: my check loop polled dom0 every 30 s from 23:20:00 while its last run (s3br3-6-stock) was still
  going. That made 6 logins inside that run, 3 of them inside scored windows (repeats 2 and 3, 6.3-11.7 s after the
  raise, after the lift, the target write and any shortfall, which are over within 1.5 s). Repeat 3 was dropped by
  the gate anyway; repeat 2 counted and had no shortfall. The two memory checks of the grower at 22:28 and 22:50
  ran between series.
- dom0 cron: the hourly jobs at 22:00/22:01 fell into the dry series (not pooled) and at 23:00/23:01 into
  s3br3-2-patched, 53-113 s before its repeat 4, outside the scored windows (`runs/s3contam-all.txt`).
- dom0's NetworkManager retried DHCP on an unused network port every 45 s for the whole session. 63 retries fell into
  scored windows (22 in A, 20 in B, 21 in C). Two came within 1.5 s after a raise, both in arm B
  (s3br2-5-patched repeat 1 and s3br3-4-patched repeat 2).
- qrexec calls from the qubes: none inside any run; no `qubes.NotifyUpdates` for the whole session.
- The guests' update-check and tmpfiles-clean timers were stopped at setup; no job of either started in any guest
  during the session (guest journals, `runs/guest-s3br/*-timers.txt`).
- Nobody else used the host: only dom0 ran before my qubes were created (`raw/215423-s3br-00-precheck.txt`).

## What it shows and what it does not

It shows, on this host and in this scenario, that with the planned headroom the PR without the raised-maximum rule
leaves the qube short by 100-300 MiB and makes it swap out a few hundred MiB per growth, and that with the rule in
its v3 form the PR is back in stock's range on the target write, the shortfall and the amount swapped out. With 4
runs per arm that rules out a difference from stock of more than about 0.2 s on the target write and about 100 MiB
on swap-out, not a smaller one.

It does not show:

- main's qubesd and the guest side of main's live hotplug. As in the first 3b run, the raise is a dom0 write of
  `memory/hotplug-max`, and the grower booted with memory blocks for 8 GiB.
- The realistic variant (the maximum raised after the qube is already short). Not run.
- The rule in the form the PR has (v4). It did not run on the host. It makes the same decision as v3 on every
  recorded state (see "Which code ran"). v2 (2ca9c03f) was not run either.
- What the swap-out costs a workload. The growth took 3.00-3.01 s in every repeat of every arm, so the test's own
  grower was not slowed down, and nothing else was measured. Only arm B filled the 340 MiB zram device and went on
  to the disk swap, in 20 of its 32 repeats.
- A raise that arrives while the daemon is applying a balance. The rule can act only when that balance is done. In
  arm C this happened once in 32 raises and cost 0.15 s (s3br4-1-fix, repeat 2). With the PR's rate limit the daemon
  is inside a balance for about a tenth of the time, with stock for 96% of it.
- A quiet host, the default WARNING log level, other growth rates or timings, a host short of memory.
- Effects of the kernel taint: none are expected for a userspace daemon, and none were looked for.

## Host restore

Receipts: `raw/000201-s3br-21-restore1.txt`, `raw/000227-s3br-22-restore2-receipt.txt`,
`raw/000231-s3br-23-freshness.txt`, `raw/000342-s3br-24-leftover-check.txt`.

- The stock `qubes-qmemman` is active: pid 198982, `/usr/bin/python3 /usr/bin/qmemmand`, no `PYTHONPATH`.
- The installed qmemman files, `/usr/bin/qmemmand`, `qmemman.conf` and the unit file have the sha256 of the preflight;
  `rpm -V qubes-core-dom0` lists only `/var/run/qubes`, as before.
- All 10 throwaway qubes were shut down and removed (rc 0 each). `qvm-ls` shows default-dvm, dom0 and fedora-44-xfce,
  and only dom0 runs. There are no perf2bm units, timers or LVs.
- `/root/perf2bm-s3br` was removed after a sha256-checked copy reached AWS (`final/dom0-perf2bm-s3br-final.tgz`,
  2d3bcc7d...). A later listing through `bin/d0` found no `/root/perf2bm-s3br*`
  (`raw/000342-s3br-24-leftover-check.txt`).
- Kernel taint 12288 (O and E) at the preflight, the receipt and the later listing; no reboot.
- Freshness: at the preflight `check-upgrade` with security-testing found nothing newer. At the end it offered kernel
  6.18.66-2 (kernel, kernel-devel, kernel-modules, kernel-qubes-vm). That was after the last run, and it was not
  installed. Every run used dom0 kernel 6.18.64 and VM kernel 6.18.64-1.fc41.

## Files

All under this directory:

- `kit/` (dom0 kit, `SHA256SUMS`), `ana/` (analysis), `scripts/` (launch, fetch, overlay, end and restore scripts),
  `raw/` (every dom0 script with its output), `RUNBOOK.md` (the plan as prepared).
- `runs/`: the 27 run directories, phase logs, guest logs (`guest-s3br/`), analysis outputs (`s3rban-34.txt` primary,
  `s3rban-12.txt`, `s3rban-1234.txt`, `s3rban-34-all.txt`, `s3contam-all.txt`, `s3btrace-*.txt`), and
  `probe/g-qsamp-2250.log` (the grower's sampler log used to size the start wait).
- `final/dom0-perf2bm-s3br-final.tgz`: the dom0 work directory before its removal, without the two overlay trees and
  the pushed files; the archive holds only a sha256 list of those.
