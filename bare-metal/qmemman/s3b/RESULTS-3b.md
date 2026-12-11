# Scenario 3b: maxmem raised during a growth (qmemman PR #1006, bare metal)

Tier: REAL HW (bare metal, rented server; see the bare-metal README). Run on 2026-12-10 from 17:44 to 18:42 UTC by one test run that
owned the host. Qubes R4.3.2, Xen 4.19.6-7, dom0 kernel 6.18.64-1.qubes.fc41, qubes-core-dom0 4.3.53 (current +
security-testing; `check-upgrade` found nothing newer before and after). "Stock" is the installed qmemmand. "PR" is
PR head 221dc04 applied to 4.3.53's files: the overlay of the main qmemman test (`systemstate.py` 5e638f38, `qmemmand.py` ba21c619),
started with `PYTHONPATH`, as in scenarios 1-9. Nothing was published. Two reviews of the first version were applied;
see "Review responses" at the end.

## Result

When a qube's maximum memory is raised from 1500 to 8000 MiB at the moment it starts growing at 1 GiB/s, the PR writes
the qube's new target later than stock does: 0.79-0.90 s after the raise in all 16 repeats, against 0.36-0.98 s
(median 0.51 s) with stock. The qube's reported use passes its old allocation 0.64-0.73 s after the raise. So with the
PR the growing qube was below its reported use in 16 of 16 repeats, for 0.40-0.71 s each (median 0.50 s), by up to
76-270 MiB (median 175 MiB). With stock it was below it in 2 of 16 repeats (0.10 s at 41 MiB, 0.50 s at 303 MiB).
There was no OOM kill, and no other qube was ever below its use.

Below its reported use does not mean out of memory here. The reported use counts swapped-out pages, and the grower's
used swap before a raise grew during the session from 69 MiB to 286-425 MiB (see Setup). Only the first six scored
repeats (four stock, two PR) started with about the model's headroom, 737-764 MiB of MemAvailable in the qube. In
those the qube swapped out 205 and 189 MiB with the PR and nothing with stock. The other 26 repeats started with
953-1091 MiB available. In those it swapped out 79 MiB over 14 PR repeats (nothing in 9 of them) and 60 MiB over 12
stock repeats (all in one). So the totals, 473 MiB with the PR against 60 MiB with stock, are carried by the PR's
first two repeats and are not a fair comparison. The qube swapped something out in 7 of 16 PR repeats and in 1 of 16
stock repeats, but the amounts do not differ significantly (permutation test, p = 0.16 over the 32 repeats, p = 0.54
over the 8 run means).

The model predicted this direction for the timing, and a longer shortfall: up to 240 MiB for 2.5 s per run with the
PR, none with stock. Here the qube was below its reported use for at most 0.71 s. Once the new target was written, the
qube's memory caught up at up to 3 GiB/s and reached the peak use (about 3900 MiB) 1.8-2.0 s after the raise, while
the growth ran until 3.0 s. The modelled balloon (1000 MiB/s) never catches up with a 1024 MiB/s growth.

When the maximum is raised only after the qube is already short (the realistic variant), both versions leave it below
its reported use for about the same time: 0.91-2.01 s per repeat with stock against 1.31-1.61 s with the PR, 13.30
against 11.58 s over 8 repeats each (permutation test p = 0.13). The model also has the two equal (19.4 and 19.5 qube-s).

| | model, stock -> PR | stock, measured | PR #1006, measured |
|---|---|---|---|
| raise at the growth start: repeats with the qube below its use | | 2 of 16 | 16 of 16 |
| time below use per repeat (min / median / max) | 0 -> up to 2.5 s per run | 0 / 0 / 0.50 s | 0.40 / 0.50 / 0.71 s |
| deepest shortfall per repeat | 0 -> up to 240 MiB | 0 / 0 / 303 MiB | 76 / 175 / 270 MiB |
| time below use, all 16 repeats | | 0.60 s | 8.51 s |
| the qube's swap-out in the 6 repeats that started with 737-764 MiB available (4 stock, 2 PR) | | 0 MiB | 394 MiB (205, 189) |
| the qube's swap-out in the 26 repeats that started with 953-1091 MiB available (12 stock, 14 PR) | | 60 MiB (0-60) | 79 MiB (0-42) |
| raise after the qube is short: time below use, all 8 repeats | equal (19.4 and 19.5 qube-s) | 13.30 s | 11.58 s |

The lag at the growth start is unlikely to be chance: 16 of 16 against 2 of 16 repeats below their reported use
(Fisher's exact test, one-sided, p = 2.6e-7), mean time below use 0.53 against 0.04 s (permutation test, p = 5e-6,
the floor of 200,000 splits; `runs/s3bstats.txt`, `ana/s3bstats.py`, written after the data was seen). Both tests
treat the 32 repeats as independent, but the four repeats of a run share one daemon start. Over the 4 + 4 run means
the exact permutation test gives p = 0.029 for the time below use, the deepest shortfall and the time until the
target was written. That is the smallest value 8 runs can give.

Why the PR is late: after the raise it postpones the grower's new share until the grower has grown by about 300 MiB
(0.27-0.38 s after the raise). Then `do_balance()` waits for the other qubes to give memory back before it writes the
target (up to 5 tries of 0.1 s, the same code in both versions). With the PR that wait ran out in all 16 repeats
(0.52-0.54 s), and the qube got 5574-6433 MiB of the 5888-6781 MiB asked for. With stock, which asked for
4427-4791 MiB, it took 0.31-0.52 s (median 0.42 s) and ran out once. So the PR's new target lands 0.79-0.90 s after
the raise, but the qube's reported use, which starts 659-673 MiB under its 1484 MiB allocation, passes it 0.64-0.73 s
after the growth starts. Stock's first balance after the raise came 0.02-0.47 s after it (median 0.10 s), so its
target usually landed in time (0.36-0.98 s, median 0.51 s). Stock's two short repeats are the two where its target was
written latest (0.71 and 0.98 s). A late first balance alone did not decide it: one stock repeat whose first balance
came at 0.30 s was not short.

## The case and what the model predicts

The plan's simulation (`<run-0>/notes/qmemman-fix.md`, section 4.3, "Second known exception") has a qube
whose maximum memory is raised from 1500 to 8000 MiB at the moment it starts growing at 1 GiB/s. Before the raise it
sits at its old maximum (target 1500 MiB) with about 700 MiB of headroom. Stock qmemman rebalances at the qube's first
report and gives it its new share at once. With the PR the balance is a surplus redistribution, so it waits until the
qube has grown by 300 MiB (the growth bypass), until the qube drops below its preferred memory, or until the 5 s timer.
In the model the balloon (1000 MiB/s) then never catches up with the growth (1024 MiB/s) before the ramp ends: the qube
is short of memory for 0 -> 2.5 s per run, by up to 240 MiB. In the model's realistic variant (maxmem raised because
the qube is already short) both versions are equal.

## How the raise was produced

On `main`, where the PR is aimed, `on_property_set_maxmem()` in `qubes/vm/qubesvm.py` (upstream main e27c86b6, lines
3228-3241, added by 31a76356 "Hotplug memory for real") writes `/local/domain/<xid>/memory/hotplug-max` = maxmem x 1024
(KiB) when maxmem is set on a running qube, if qmemman is present and the qube uses memory hotplug. It sends qmemman
nothing. qmemman does not watch that key. It re-reads it in `refresh_mem_actual()` at the start of every balance and
uses it as the qube's maximum. 4.3.53's qmemman has the same code, but 4.3.53's qubesd writes the key only in
`create_qdb_entries()` (when the qube starts, or when the netvm of a running qube is set).

So each repeat wrote the key from dom0, as main's handler does (the xenstore Python binding, the same call qubesd
makes; `kit/act_s3b.py`):

1. Before the repeat, set `hotplug-max` to 1536000 KiB (1500 MiB). Then wait until qmemman has set the grower's target
   to 1500 MiB or less and its allocation followed (0-4.1 s), then wait 15 s.
2. Start `grow3gw.py` in the grower through `qvm-run -p`. It prints `ready` and waits on stdin.
3. Write `hotplug-max` = 8192000 KiB (8000 MiB), then send the start line at once. The guest answers `started` right
   before its first 64 MiB chunk. dom0 records the write and the answer with `time.monotonic()`. The answer came
   0.4-2.0 ms after the write began, which bounds the gap between the two events (the brief asked for 10 ms or less).

The grower was started with maxmem 8000, so its kernel can use up to 8000 MiB. At the setup check it had 64 memory
blocks of 128 MiB (8 GiB), 5.2 GiB of them ballooned out, and its MemTotal at the end of each ramp was 3985-7849 MiB.
`qvm-prefs` kept saying maxmem 8000 the whole time; only qmemman's view changed.

## Setup

- The host was free and matched its recorded state before the start: only dom0 ran, stock qmemmand (pid 42174) had the original
  sha256 of its files, `rpm -V qubes-core-dom0` listed only `/var/run/qubes`, there were no perf2bm units or LVs, and
  `check-upgrade` with security-testing found nothing newer (`raw/174424-s3b-00-precheck.txt`).
- Ten throwaway qubes from fedora-44-xfce, as in scenario 2: the grower `g` (maxmem 8000) in place of i1, the churn
  qubes `c1`-`c3` (used memory +85 / -85 MiB every second, `churn.py`) and the idle qubes `i2`-`i7`. All PVH, 400 MiB
  initial memory, maxmem 4000 MiB except the grower, 2 vCPUs, no network, guest sampler running
  (`raw/175102-s3b-01-setup.txt`).
- The grower held 384 MiB on top of its idle 416 MiB (`hold.py`), so it reported 811-825 MiB of use before every
  raise, the model's 800 MiB. Before every raise it had a 1500 MiB target and a 1484 MiB allocation.
- The grower's real headroom was the model's 700 MiB only at the start. The reported use counts swapped-out pages, and
  nothing emptied the grower's swap between repeats. Its used swap before a raise was 69-97 MiB in the dry run and the
  first six scored repeats (s3b1-1-stock, and repeats 1-2 of s3b1-2-patched), 286-425 MiB in the other 26 repeats of
  series 1 and 2, and 425-443 MiB in series R (`runs/guest-s3b/perf2bm-qm-g.log`). Its MemAvailable before a raise was
  737-764 MiB, then 953-1091 MiB, then 1091-1110 MiB (the `memavail_before_kB` field of each repeat's `grow_end` mark).
- About 23 GiB to spare (qmemman's `total_available_mem`, `availcmp.py`), so the case is about timing, not shortage.
  No repeat reached qmemman's low-memory path.
- Both daemons ran at INFO (log-level 20) in a transient unit with `LogRateLimitIntervalSec=0`, as in scenarios 2 and
  3, and were switched with `arm.sh`.
- The growth is the one from scenarios 2 and 3: 3 GiB in 64 MiB chunks at 1 GiB/s, every page touched, held 5 s, then
  freed (`grow3gw.py` is `grow3g.py` plus the start signal).
- The recorder sampled every qube's allocation every 0.1 s and logged every xenstore write under `memory/` (`rec2.py`).
  Each repeat is scored from the raise to 10 s after the growth ended, as in scenario 3 (`s3an.py`).

| series | runs, in order | raise | UTC |
|---|---|---|---|
| dry run | s3bD-1-stock (1 repeat, not pooled) | at the growth start | 17:55:17-17:56:09 |
| 1 | stock, patched, stock, patched (4 repeats each) | at the growth start | 17:57:58-18:09:41 |
| 2 | patched, stock, patched, stock | at the growth start | 18:12:38-18:24:23 |
| R | stock, patched, stock, patched | once the grower reports 100 MiB over its cap | 18:26:05-18:37:56 |

## Measurements: raise at the start of the growth

16 repeats per arm (4 runs of 4), min / median / max per repeat (`runs/s3ban-12.txt`, `ana/s3ban.py`). "Below use" means
the qube's Xen allocation was under the used memory it last reported (meminfo-writer's figure, which counts swap), from
the 0.1 s samples, as in scenario 3. It misses shortfalls under about 50 MiB. It also counts the swap the qube already
used before the raise (69-425 MiB here). So it shows that the target lagged the reported use, not that the qube was
out of memory.

| | stock | PR #1006 |
|---|---|---|
| repeats with the qube below its use | 2 of 16 | 16 of 16 |
| time below use | 0 / 0 / 0.50 s | 0.40 / 0.50 / 0.71 s |
| deepest shortfall | 0 / 0 / 303 MiB | 76 / 175 / 270 MiB |
| the qube's swap-out (swap-in) | 0 / 0 / 60 MiB (0) | 0 / 0 / 205 MiB (0-1 MiB) |
| the qube's used swap before the raise | 69 / 338 / 425 MiB | 69 / 363 / 365 MiB |
| the qube's MemAvailable before the raise | 737 / 1004 / 1091 MiB | 739 / 1030 / 1032 MiB |
| from the raise to the first balance that raised the qube's target | 0.02 / 0.10 / 0.47 s | 0.27 / 0.31 / 0.38 s |
| growth written to xenstore by then (growth read by the daemon) | 0 / 96 / 453 MiB (0 / 0 / 0) | 262 / 326 / 390 MiB (262 / 326 / 390) |
| from the raise until a target above 1500 MiB was written | 0.36 / 0.51 / 0.98 s | 0.79 / 0.84 / 0.90 s |
| of that, the wait for donors before the target was written | 0.31 / 0.42 / 0.52 s | 0.52 / 0.52 / 0.54 s |
| time the target was below the qube's reported use | 0 / 0 / 0.26 s | 0.11 / 0.13 / 0.23 s |
| from the raise until the allocation reached the peak use (about 3900 MiB) | 1.63 / 1.85 / 2.29 s | 1.79 / 1.91 / 2.01 s |
| applied balances per repeat | 83 / 98 / 107 | 5 / 5 / 6 |
| `memory/target` writes per repeat | 913 / 1078 / 1177 | 49 / 55 / 65 |
| time from the last applied balance to the raise | 0 / 0.13 / 0.67 s | 0.01 / 0.46 / 4.71 s |
| donor-wait warnings per repeat (`still holds more`, total) | 0 / 0 / 2 (5) | 1 / 3 / 6 (46) |
| OOM kills, tracebacks, `did not react` warnings | 0, 0, 0 | 0, 0, 0 |

The donor-wait warnings are the lines `do_balance()` logs when its wait for donors runs out, one for each donor that
still holds more than it was assigned. With the PR, 38 of the 46 came at the balance that raised the qube's target
(+0.79 to +0.90 s after the raise), the rest later in the window. With stock, two of the five came in its deepest
repeat (s3b2-4-stock, repeat 3, at +0.46 and +0.98 s).

The PR's deepest repeat (s3b1-4-patched, repeat 3, `runs/s3btrace-1-4p-r3.txt`), with times from the raise:

| time | what happened |
|---|---|
| -0.273 s | last applied balance before the raise: the qube at its 1500 MiB cap, using 813 MiB |
| 0 | `hotplug-max` = 8000 MiB written; the growth starts 0.5 ms later |
| +0.04, +0.14, +0.24 s | the qube reports 883, 1011 and 1075 MiB; the daemon handles each report and postpones the balance |
| +0.345 s | report of 1187 MiB: balance applied (urgent and growth bypass both true), request 6781 MiB for the qube |
| +0.55 to +0.65 s | the qube's use passes its 1484 MiB allocation (reports of 1396 and 1515 MiB) |
| +0.880 s | target written: 5953 MiB, because the wait for donors gave up after 0.5 s and handed out what was free |
| +1.31 to +1.51 s | the allocation passes the use (2008 against 2106 MiB, then 2542 against 2358 MiB); from +1.1 s it rises at 1.6-3.1 GiB/s |

## Which code path raised the target

With the PR, the first balance after the raise that raised the qube's target came through these paths, classified
from the daemon's `stat:` lines in the order of the PR's `do_balance()`:

| path | repeats |
|---|---|
| growth bypass: the qube's use grew by more than 300 MiB since the last applied balance | 9 |
| urgent: the qube was below its preferred memory (1.3 x use over its 1500 MiB target) | 6 |
| timer: 5 s after the previous applied balance | 1 |
| first report of a new qube | 0 |

The urgent cases are reports that passed 1154 MiB of use (1500 / 1.3) in the same step that passed the 300 MiB line.
The PR's postponement was active at every raise: its last applied balance had come 0.01-4.71 s before, inside its 5 s
interval, because the churn qubes keep the timer running.

Stock runs every significant balance at once, and its first balance after the raise read the new maximum and raised
the target in all 16 repeats. In all 16, its `stat:` lines at that balance still showed the qube's pre-growth use
(811-825 MiB), so that balance came from another qube's report, not from the grower's. Stock's two short repeats:

- s3b2-4-stock, repeat 3 (0.50 s, 303 MiB, 60 MiB swapped out). 0.05 s before the raise the daemon started a balance
  that waited for i7 to give memory back. The wait ran out at +0.462 s ("dom '156' still holds more memory than
  assigned"), and only then did the daemon get to the next report: its first balance at +0.466 s, the target written
  at +0.982 s (`runs/s3btrace-2-4s-r3.txt`). This is the `do_balance()` wait loop already seen in scenario 3.
- s3b1-3-stock, repeat 2 (0.10 s, 41 MiB). No balance was applied between -0.03 s and +0.278 s, and the target was
  written at +0.708 s (`runs/s3btrace-1-3s-r2.txt`).

## Realistic variant: raise once the qube is short

Same setup, but the raise came when the grower first reported 100 MiB more than its 1500 MiB cap: at 1621-1720 MiB,
0.77-0.86 s after the growth started. 8 repeats per arm (2 runs of 4), min / median / max (`runs/s3ban-R.txt`).

| | stock | PR #1006 |
|---|---|---|
| repeats with the qube below its use | 8 of 8 | 8 of 8 |
| time below use | 0.91 / 1.77 / 2.01 s | 1.31 / 1.46 / 1.61 s |
| time below use, all 8 repeats | 13.30 s | 11.58 s |
| deepest shortfall | 382 / 668 / 774 MiB | 509 / 584 / 643 MiB |
| the qube's swap-out, all repeats (per repeat) | 2808 MiB (105-475) | 2557 MiB (221-423) |
| from the raise to the first balance that raised the target | 0.01 / 0.10 / 0.26 s | 0.01 / 0.08 / 0.10 s |
| from the raise until the new target was written | 0.35 / 0.53 / 0.69 s | 0.53 / 0.62 / 0.66 s |
| path | first balance after the raise | urgent in 8 of 8 |
| applied balances per repeat | 88 / 96 / 105 | 5 / 5 / 6 |
| donor-wait warnings per repeat (`still holds more`, total) | 0 / 0 / 9 (11) | 6 / 7.5 / 9 (61) |

Both versions raise the target within 0.26 s of the raise and then wait for donors: stock 0.32-0.52 s (the wait ran
out in 2 of 8 repeats), the PR 0.52-0.56 s (it ran out in 8 of 8). The spreads overlap, and the difference in mean
time below use is not significant (p = 0.13). The PR's balance was urgent in 8 of 8 repeats and asked for the full
8000 MiB. The report that set it off was the grower's own in 4 repeats and a churn qube's in 4. In 7 of 8 repeats
stock's first balance after the raise still used the grower's pre-growth use (its event backlog under the churn load,
as in scenario 2) and asked for 4343-4675 MiB; in the eighth it had 1509 MiB and asked for 7261 MiB. Either target
covers the peak use of about 3900 MiB. Every repeat of this series started with 425-443 MiB of used swap in both
arms, so the arms are comparable with each other, but the times below use overstate the real shortage in both.

## What the emulation covers and what it does not

It covers the qmemman side. The daemon under test sees exactly what main's handler produces: a new
`memory/hotplug-max` value, no request, picked up at the next balance. The PR's qmemman logic is the same on main and
in the overlay. Between main + 221dc04 and 4.3.53 + 221dc04, `algo.py` is identical, `systemstate.py` differs by one
import line and `qmemmand.py` only in its logging setup, and upstream main has no qmemman commit after the PR's base.

It does not cover:

- main's qubesd itself: the property handler, the Admin API call, and how long after a user's `qvm-prefs` the key
  changes. Here the key change and the start of the growth were 0.4-2.0 ms apart on purpose, the model's worst timing.
- The guest side on main. A qube started there with maxmem 1500 boots with memory blocks for about 1500 MiB and has to
  hotplug more when its target rises, which can add delay. Here the grower booted with 8 GiB of blocks.
- A real 8 GiB machine or a host short of memory. The host had about 23 GiB to spare, as the brief asks.
- The default log level. Both daemons ran at INFO, as in scenarios 2 and 3, so that every applied balance is logged.
- A quiet host. The PR postpones only in the 5 s after an applied balance. Here the churn qubes kept that interval
  running at every raise. With no balance in the 5 s before the raise the PR does not postpone, so it should behave
  like stock. That case was not run.
- A raise that comes well before the growth. By the code, once any qube has reported after the raise, the PR applies
  the new maximum at most 5 s after its previous balance. So the delay needs a growth that starts within 5 s of the
  raise. Only a gap of 0.4-2.0 ms was run.
- The model's headroom in most repeats. 26 of the 32 repeats started with about 1 GiB available in the grower instead
  of 700 MiB (see Setup).

## Not shown

How large the shortfall is when the grower starts every repeat with its swap empty. Only 6 of the 32 scored repeats
(4 stock, 2 PR) started with the planned headroom, too few to size it: in those the PR's qube swapped out 205 and
189 MiB and stock's nothing. A rerun that empties the grower's swap before every repeat, with the
raised-maximum rule as a third arm, is in [`../s3b-rerun/RESULTS.md`](../s3b-rerun/RESULTS.md). Over 16 repeats per
version the qube fell below its reported use 16 times with the PR alone (by 106-307 MiB), once with the rule and
twice with stock.

## 4.3.53's own path: `qvm-prefs maxmem`, then a netvm change

Shown once, after the timed runs, on two more throwaway qubes (`x`, maxmem 4000, and `n`, `provides_network` True;
`raw/183927-s3b-06-netvm-path.txt`). The netvm qube has to be running: 4.3 refuses to attach a running qube to a
stopped netvm.

| step | `qvm-prefs` maxmem | `memory/hotplug-max` |
|---|---|---|
| x started | 4000 | 4096000 KiB |
| `qvm-prefs perf2bm-qm-x maxmem 8000` (rc 0), 5 s later | 8000 | 4096000 KiB (unchanged) |
| `qvm-prefs perf2bm-qm-x netvm perf2bm-qm-n` (rc 0, 0.19 s), right after | 8000 | 8192000 KiB |
| netvm set back to none | 8000 | 8192000 KiB |

So on 4.3.53 a netvm change after `qvm-prefs maxmem` delivers the new maximum to qmemman through the same key. That
needs a NetVM-providing qube, and the timing is up to the user, so it cannot reproduce the timed case. The key change
is what this shows. x's target was still rising after its start and stayed under the old 4000 MiB maximum, so this
step says nothing about qmemman's reaction.

## Contamination checks

- My SSH logins: none inside any series (`runs/guest-s3b/dom0-qrexec-cron-ssh-since-1750.txt`, `runs/s3contam-all.txt`).
  Each series' launch login came 8-9 s before the series started and ended about 3 s after it, inside the first run's
  10 s lead-in, about 30 s before its first scored window. The checks and fetches came after each series had ended
  (18:11:25, 18:24:48 and 18:38:19 onwards, against ends at 18:09:41, 18:24:23 and 18:37:56).
- dom0 cron: `qvm-sync-clock` at 18:00:00 (0.13 s), 11.4 s into the scored window of s3b1-1-stock, repeat 3, a stock
  repeat with no shortfall whose target had been written 0.49 s after the raise. `run-parts /etc/cron.hourly` at
  18:01:00, 21 s before s3b1-2-patched, repeat 1.
- qrexec calls from the qubes: only at boot (17:51-17:52: Notifications, WindowIconUpdater, GetDate) and from the
  netvm demonstration's two qubes at 18:39:40-18:39:57, after the last run. None inside any run.
- The guests' 5-minute update check (`qubes-update-check.timer`, OnBootSec=5min, then every 2 days) ran in all 10 qubes
  from 17:56:30 to 17:57:28 (0.5-0.75 s each), after the dry run and before series 1. It made no qrexec call to dom0:
  there is no `qubes.NotifyUpdates` line in dom0's journal for the whole session.
- The guests' `systemd-tmpfiles-clean` (OnBootSec=15min) ran once in each qube between 18:06:29 and 18:07:51, about
  0.1 s each (guest journals, corrected by the measured clock offsets; `runs/s3bstats.txt`). Six fell inside scored
  windows: the grower's and c1's in s3b1-3-stock, repeat 4 (+8.40 and +14.69 s after the raise), and c3's, i3's, i4's
  and i6's in s3b1-4-patched, repeat 1 (+3.29 to +16.12 s). All came after the repeat's lift, target write and
  catch-up, which were over by +2.3 s, and both repeats lie inside their arm's spread.
- Other qubes: the guest samplers show no swap-out in any qube but the grower, and a few qubes swapped in 1-3 pages
  over a run (`runs/s3sum.txt`). No qube other than the grower was ever below its use.
- Nobody else used the host: only dom0 ran before my qubes were created (`raw/174424-s3b-00-precheck.txt`).

## Host restore

Receipts: `raw/184109-s3b-21-restore1.txt`, `raw/184136-s3b-22-restore2-receipt.txt`, `raw/184139-s3b-23-freshness.txt`.

- The stock `qubes-qmemman` is active: pid 88890, `/usr/bin/python3 /usr/bin/qmemmand`, no `PYTHONPATH` in its
  environment. The PR daemon ran only in the transient units, which are gone.
- The installed `systemstate.py`, `algo.py`, `qmemmand.py`, `/usr/bin/qmemmand`, `qmemman.conf` and the unit file have
  the same sha256 as in the precheck. `rpm -V qubes-core-dom0` lists only `/var/run/qubes`, as before.
- All 12 throwaway qubes (g, c1-c3, i2-i7, x, n) were shut down and removed (rc 0 each). `qvm-ls` shows default-dvm,
  dom0 and fedora-44-xfce, and only dom0 runs. There are no perf2bm units, timers or LVs, and the fail-safe timer was
  stopped.
- `/root/perf2bm-s3b` (overlay, kit, runs) was removed after a sha256-checked copy reached AWS
  (`final/dom0-perf2bm-s3b-final.tgz`, 6a8a67b7...). At that point the overlay still had the patched sha256. The
  receipt's own listing still shows `/root/perf2bm-s3b-script.numwNC`, the runner's temporary copy of the receipt
  script, which `bin/d0run` deletes when the script ends. No later listing was recorded.
- default-dvm still has the empty `preload-dispvm` feature that an earlier test left.
- `check-upgrade` with security-testing found nothing newer after the restore (rc 0).

## Files

All under this directory:

- `kit/`: the dom0 kit with `SHA256SUMS`. New: `act_s3b.py`, `act-s3b.sh`, `grow3gw.py`, `phaseS3b.sh`, `setup-s3b.sh`.
  Copied from `kit2/` with only the dom0 path changed to `/root/perf2bm-s3b`: `lib.sh`, `arm.sh`, `scen.sh`,
  `collect-guest.sh`. Copied unchanged: `rec2.py`, `qsamp.py`, `churn.py`, `hold.py`, `availcmp.py`. The kit2 sources'
  sha256 at copy time are in `kit2-source-sha256.txt`.
- `ana/`: `s3an.py`, `s3contam.py` and `s3sum.py` copied unchanged from `kit2/`; new: `s3ban.py` (per-repeat raise
  analysis), `s3btrace.py` (one repeat's timeline), `s3bstats.py` (tests and the guests' timer jobs),
  `s3breview.py` (the review round's checks, `runs/s3breview.txt`), `fetch.sh`.
- `scripts/`: launch, fetch, end and restore scripts; `raw/`: every dom0 script with its output (`bin/d0run`).
- `runs/`: the 13 run directories, the phase logs, the guest logs (`guest-s3b/`) and the analysis outputs.
- `final/dom0-perf2bm-s3b-final.tgz`: the whole dom0 work directory before its removal.

