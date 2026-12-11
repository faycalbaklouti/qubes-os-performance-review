# qmemman PR #1006 on real hardware: bare-metal A/B and section-10 scenarios

Evidence tier: **REAL HW (bare metal, rented server)**. PR https://github.com/QubesOS/qubes-core-admin/pull/1006,
head `221dc04dff9f18a7c0e052ba626e3f596fba3e2a` (the same patch file as the nested-lab run). Run on 2026-12-10,
11:38-13:31 UTC; scenario 3 on the same day, 15:19-16:14 UTC. Raw files: AWS
`./`; paths below are relative to it.

## Result in plain words

On one rented server running Qubes OS 4.3.2 on bare metal (Xen directly on the hardware, 32 GiB; a lab install
without disk encryption and without sys-net, sys-firewall or sys-usb; 10 running qubes, 3 of them changing their memory
use by 85 MiB every second), the patched qmemmand applied **49 balances per 240 s window, against 1203-1283 for the
stock daemon**. That held in both patched windows and all four stock windows around them. It wrote `memory/target`
539 times per window instead of 13,225-14,108. The stock daemon was busy all the time, and a memory report waited a
median of 3.6-17.0 s before it was handled (INFO log level). So 1203-1283 is the most stock managed under this load,
not what the load asked for. The qubes' `xen-balloon` kernel threads used about 9 times less CPU time, as the guest
kernels account it. Xen's own accounting of all CPU time the 10 qubes used shows 105-110 s against 678-691 s per
270 s. Both are reported, not a designed CPU comparison.

The patched daemon also reacted faster where a qube needs memory. When one qube grew by 3 GiB in 3 s while the others
kept churning, the patched daemon raised its target to maxmem 0.2-0.5 s later every time, and the qube never swapped.
The stock daemon was working through a backlog of memory reports: in 5 of 6 repeats it reacted seconds late or not at
all, and the qube swapped out 4.9 GiB in total. A newly started qube got its memory share 0.2-0.6 s after its first
report with the patched daemon. In 10 of 14 starts, the stock daemon had not set the new qube's target at all before
the test qube shut down, about 4.5 s after that report.

Every section-10 scenario of the main run met its pass rule: restart while balancing, PVH and HVM starts during
postponed balances, preloaded disposables, fast growth, an idle system and a Firefox session on a local test page, a
hostile rising meminfo writer, and memory handout after a shutdown. Each ran once per arm. After a shutdown the patched
daemon ran its next balance 3.7-3.9 s after the qube was released, and Xen free memory was back at its old level at the
next 1 s sample (4.3-4.6 s). The stock daemon balanced 3-5 ms after the release. The 6 s limit is the PR's own 5 s
interval plus a margin, so meeting it only shows that the timer works.

In the main run there was no traceback, no OOM kill and no swap-out with the patched daemon. Apart from the
"Xen free ... too small" error line that both versions log, its only warnings about memory handling came in scenario
7, for one of three preloaded disposables: "slow transfer speed of 0MiB/s on the last second" from qmemmand and
"Failed to set memory" from qubesd. The stock daemon skipped that step (shrinking a disposable before it is paused)
because of its backlog. With the PR, one such request held the daemon's lock for 3.06 s. Scenarios 6, 10 and the
suspend part of 9 were not run (see "Not run").

Scenario 3 (memory short) was run later, in a separate session. Holding qubes left the daemon about 3, 2 or 0.2 GiB to
spare, and one qube then grew by 3 GiB (1 GiB at the last level) at 1 GiB/s, in 64 repeats. Both versions ran
qmemman's low-memory path in every repeat. Where about 1 GiB of the qube's use could not be served, both left it
equally short. At the mildest level 3 of the 32 growths fell short at all, the three that started with the least
spare memory: two with stock (0.6-0.7 s, up to 352 MiB, while the daemon waited 0.5-0.6 s inside one balance) and
one with the PR (5.5 s, up to 121 MiB, right after the guests' update check had raised the use of two other qubes).
At the tightest level one of the PR's 8 growths stalled for 18 s after a low-memory decision gave the qube 1 MiB
instead of the usual 31 MiB. Stock's code decides the same on that input, and why the qube's kernel then stalled was
not traced. None of the four repeats traces to the PR's rate limit or to its changed significance test. The median
time below demand per growth was the same in both arms at the two milder levels and 0.05 s apart at the tightest,
and the run is too small to tell the versions apart. A real 8 GiB machine was not tested.

Two observations concern the existing code more than the PR. With the stock daemon, four idle qubes kept reporting
memory changes one to two times a second each, and the daemon kept balancing 4-5 times a second for the 5.5 minutes
that were watched after the load stopped (one run). A stock daemon that took over a settled system stayed quiet, so
this needs a start. The cause was not traced. Both versions log "Xen free = ... too small to satisfy assignments!"
(stock 34-44 times per window, patched 2).

## What was compared

| | stock | patched |
|---|---|---|
| code | qubes-core-dom0 4.3.53 as installed in dom0 (`rpm -V`: only `/var/run/qubes` differs, as on every 4.3 dom0) | the same installed tree with the PR's three files replaced, run from an overlay directory |
| `qubes/qmemman/systemstate.py` | `2694ab8b837045a038716bbc3dca8ce84f60a12da1cb95104fecd6f153417d2e` | `5e638f387f7d10b8759c38a403edbc3db9eaa8c3b126c28866fe7400200a39dc` |
| `qubes/tools/qmemmand.py` | `40f62ce8487919270a17f9fb61186e5a146ee2b67332cb2600fc57d0aaf32111` | `ba21c619a69f708e3c0b8243ccb73a9d23d55d4b9065dbbc7a2f003047d0edb9` |
| `qubes/tests/qmemman.py` (not run by the daemon) | `1531677e...` | `5047b67a...` |

- Patch: `kit/0001-qmemman-do-not-re-balance-surplus-on-every-meminfo-u.patch` (sha256 `7a420849...22e0`), the PR head
  `221dc04d` (same file as in the nested-lab run).
- How the overlay was built: dom0's own installed `qubes` package was copied out over SSH (`tar`, sha256 of the three
  files equal on both ends, `overlay-build/dom0-sha256.txt` and `aws-installed-sha256.txt`). On AWS, `patch -p1`
  applied every hunk with offsets of -1/-2 lines and no fuzz (`overlay-build/patch-apply.log`). The patched files are
  byte-identical to the nested lab's (`cmp`), and have the expected sha256. dom0 has no `patch`, so only the three
  patched files were copied back (sha256 checked in dom0). In dom0, `cp -a` of the installed package into
  `/root/perf2bm-qm/overlay` plus those three files gave an overlay where `diff -rq` against the installed tree lists
  only them. `PYTHONPATH=/root/perf2bm-qm/overlay` imports the patched module (`MIN_SURPLUS_BALANCE_INTERVAL_S 5`),
  no PYTHONPATH imports the stock one, and the installed files kept their sha256 (`raw/*-02-overlay.txt`).

## Machine and versions

- OVH dedicated server RISE-1 (rbx8): Intel Xeon E-2386G, 6 cores (Xen `smt=off`, so 6 CPUs), 32 GiB DDR4 ECC
  (Xen `total_memory` 32658 MiB), Samsung PM9A1 NVMe. Xen runs directly on the hardware: **REAL HW (bare metal,
  rented server)**. It is a server board: no GPU (dom0 X on the BMC VGA), no S3 suspend.
- Qubes OS R4.3.2, dom0 updated on 2026-12-10 to current + security-testing (see the bare-metal README): Xen 4.19.6-7.fc41
  (`xl info`: 4.19.6, built "Fri Dec 4 04:44:15 UTC 2026"), dom0 kernel 6.18.64-1.qubes.fc41, qubes-core-dom0
  4.3.53-1.fc41, qubes-core-dom0-linux 4.3.26, qubes-gui-daemon 4.3.20, qubes-utils 4.3.19, python3-xen 4.19.6-7.
  Xen command line: `dom0_mem=min:1024M dom0_mem=max:4096M ucode=scan smt=off gnttab_max_frames=2048 ...`
  (`raw/*-00-precheck.txt`).
- Template fedora-44-xfce, updated 2026-12-10 11:32-11:35 UTC with
  `dnf -y --refresh --enablerepo=qubes-vm-r4.3-security-testing upgrade` (rc 0, `TEMPLATE_UPDATE_RC=0` in dom0
  `/root/perf2bm/tplupdate.out`, checked before the first qube was created). In the qubes: qubes-core-agent 4.3.48,
  qubes-gui-agent 4.3.21, qubes-core-qrexec-vm 4.3.15, qubes-utils 4.3.19 (ships meminfo-writer), firefox 162.0,
  xen-runtime 4.21.2 (guest tools); kernel 6.18.64-1.qubes.fc41 from dom0 (`raw/*-04-qube-setup.txt`).
- Qubes before the test: dom0, fedora-44-xfce, default-dvm. No sys-net/sys-firewall/sys-usb (the NIC stays in dom0),
  so the qubes have no network.
- Other lab deviations from a stock install (see the bare-metal README): no disk encryption, NetworkManager and sshd in dom0 with root
  key login, a generic initramfs, a serial console, and lightdm autologin of `user` (an XFCE session on the BMC VGA).

## Method (core A/B)

The nested-lab method ("Method" in the nested lab's `AB-RESULTS.md`) was kept, with the
changes listed below.

- Qubes: 10 throwaway AppVMs from fedora-44-xfce with the lab's prefs (memory 400 MiB, maxmem 4000 MiB, PVH,
  2 vCPUs, no netvm): `perf2bm-qm-c1..c3` run the load, `perf2bm-qm-i1..i7` stay idle. With dom0 that is 11 domains
  with memory balancing.
- Why 10 and not 6: with 32 GiB, 6 such qubes would all sit at their 4000 MiB maxmem, so memory would not be contended
  and stock qmemmand would behave differently from the lab (the lab's 16 GiB was contended). With 10 qubes the
  measured targets were 2453-3074 MiB, below maxmem, with Xen free memory at 376 MiB before the first window
  (`raw/*-05-contention.txt`). The qubes' maxmem reaches qmemman as `memory/hotplug-max` = 4096000 KiB (these qubes
  use memory hotplug; `memory/static-max` follows the target).
- Load: the lab's `churn.py` (sha256 `11ad98d8...`, unchanged) in c1-c3 as `systemd-run --unit=perf2bm-churn`. It
  allocates 85 MiB, holds it 1 s, frees it, waits 1 s, all the time, through every window of both series.
- Daemon in each window: `qubes-qmemman.service` stopped, then the same transient unit for both arms:
  `systemd-run --unit=perf2bm-qmd-<window> -p Type=notify /usr/bin/qmemmand -c /root/perf2bm-qm/qmemman-info.conf`,
  plus `-E PYTHONPATH=/root/perf2bm-qm/overlay` only for the patched arm (checked in `/proc/<pid>/environ` by the
  driver). The config is `/etc/qubes/qmemman.conf` with only `log-level = 30` changed to `20`.
- Order: series 1 stock -> patched -> stock, then series 2 stock -> patched -> stock, back to back, each window
  30 s warm-up + 240 s, the same as the lab's first run. At the end of each series the stock service was started
  again (`series.sh` exit trap); a detached fail-safe timer would have done the same if the script had died.
- Window driver `driver2.sh`, recorder `rec2.py`, counts `analyze.py`:
  - `driver2.sh` is the lab's `driver.sh` with paths under `/root/perf2bm-qm`, the wall clock added to the T0/T1
    lines, and load/Xen memory/`who` in the pre/post snapshots.
  - `rec2.py` is the lab's `rec.py` plus two lines per second: Xen free memory (`xc.physinfo()`) and dom0
    MemAvailable/pswpin/pswpout.
  - `analyze.py` is the lab's file, unchanged (sha256 `81dd6bf3...`), for every count in the lab's table.
- Extra metrics (`analyze2.py`): Xen free memory once a second, the full distribution of gaps between balances, and
  from a guest sampler `qsamp.py` in each of the 10 qubes (one line per second, started before series 1): lowest
  MemAvailable, MemTotal range, pswpin/pswpout, OOM kills and CPU ticks of the `xen-balloon` kernel thread. Guest
  lines are matched to the window by wall clock; each qube's clock offset to dom0 was measured after the series
  (`runs/guest-core/offsets.txt`).
- Transport: SSH from the AWS lab host to dom0 (root key), every command logged in `raw/` (script + output). During a
  counting window nothing was run in dom0 except the series itself; one check of window 1's files ran during window
  2's warm-up (11:53:42 UTC, before its T0).

Deviations from the lab method, and why:
1. 10 qubes instead of 3 plus the lab's service qubes (see above: contention).
2. Extra sampling (X/D lines in the recorder, guest sampler). Both are read-only, once a second, and identical in
   both arms.
3. SSH instead of hvc1, and no AWS-side host sampler (it watched other `dom0-exec` users of the shared nested lab;
   this host has no other users). SSH logins during windows would appear as `sshd` lines in the window's journal.
4. Two series instead of one, to give a spread.

## Core result: two stock -> patched -> stock series

Six windows of 240 s, each after a 30 s warm-up, with the same churn load running without a break. Counts are inside
[T0, T1). Raw: `runs/<window>/` (driver log, recorder trace, daemon journal, whole journal, snapshots),
`summary.json` (lab `analyze.py`, unchanged), `summary2.json` (`analyze2.py`), `runs/core-table.md`,
`runs/core-aggregate.json`, `runs/core-errcount.txt`. Every fetched tarball `runs/<name>.tgz` had the same sha256 in
dom0 and on AWS (`runs/FETCH-LOG.txt`; all 25 still match it).

| | s1w1 stock | s1w2 patched | s1w3 stock | s2w1 stock | s2w2 patched | s2w3 stock |
|---|---|---|---|---|---|---|
| daemon pid (unit perf2bm-qmd-&lt;window&gt;) | 8558 | 8705 | 8945 | 9156 | 9281 | 9437 |
| window (UTC) | 11:49:21-11:53:21 | 11:53:52-11:57:53 | 11:58:23-12:02:23 | 12:03:14-12:07:14 | 12:07:46-12:11:46 | 12:12:17-12:16:17 |
| window length | 240.07 s | 240.06 s | 240.07 s | 240.07 s | 240.07 s | 240.08 s |
| meminfo reports (input), churn qubes c1/c2/c3 | 2510 (257/264/262) | 857 (252/256/261) | 2526 (257/248/263) | 2539 (262/257/256) | 843 (252/248/260) | 2533 (262/260/256) |
| meminfo reports of the idle qubes i4/i5/i6/i7 | 529/487/377/319 | 23/15/30/20 | 530/475/393/360 | 520/497/388/359 | 34/17/20/12 | 542/474/388/351 |
| meminfo reports of the idle qubes i1/i2/i3, dom0 | 5/4/4, 2 | 0/0/0, 0 | 0/0/0, 0 | 0/0/0, 0 | 0/0/0, 0 | 0/0/0, 0 |
| **applied balances** | **1283** | **49** | **1209** | **1203** | **49** | **1213** |
| gap between balances min / median / max | 0.007 / 0.120 / 0.823 s | 0.321 / 5.004 / 5.005 s | 0.004 / 0.120 / 1.032 s | 0.006 / 0.121 / 0.922 s | 0.329 / 5.004 / 5.005 s | 0.007 / 0.119 / 1.033 s |
| gap p10 / p90 | 0.107 / 0.320 s | 5.004 / 5.005 s | 0.108 / 0.412 s | 0.107 / 0.413 s | 5.004 / 5.005 s | 0.108 / 0.413 s |
| gaps under 4.9 s | 1282 | 1 | 1208 | 1202 | 1 | 1212 |
| **`memory/target` writes** (= daemon `mem-set` lines) | **14108** (= 14108) | **539** (= 539) | **13279** (= 13279) | **13225** (= 13225) | **539** (= 539) | **13335** (= 13335) |
| memory moved (sum of target changes) | 915,968 MiB | 105,352 MiB | 929,693 MiB | 927,482 MiB | 103,346 MiB | 952,352 MiB |
| balances that hit the 0.5 s donor-wait timeout | 1 of 1283 | 0 of 49 | 3 of 1209 | 0 of 1203 | 0 of 49 | 1 of 1213 |
| below-pref balances / tracebacks | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| ERROR "Xen free ... too small to satisfy assignments" | 35 | 2 | 44 | 34 | 2 | 38 |
| ERROR "Xen free ... below acceptable value" | 0 | 0 | 0 | 0 | 0 | 0 |
| balances per meminfo report | 0.51 | 0.06 | 0.48 | 0.47 | 0.06 | 0.48 |
| target writes per meminfo report | 5.62 | 0.63 | 5.26 | 5.21 | 0.64 | 5.26 |
| qmemmand CPU, /proc / cgroup (reported, not a claim) | 8.97 / 8.98 s | 2.85 / 2.85 s | 8.81 / 8.81 s | 8.94 / 8.94 s | 2.81 / 2.80 s | 8.65 / 8.65 s |
| Xen free memory min / median / max (1 s samples) | 215 / 489 / 1354 MiB | 264 / 264 / 1047 MiB | 202 / 457 / 1284 MiB | 202 / 434 / 1499 MiB | 264 / 264 / 923 MiB | 210 / 455 / 1292 MiB |
| xen-balloon CPU ticks (1/100 s), busiest qube | 7291 (i4) | 1539 (c2) | 7482 (i5) | 7746 (i4) | 1611 (c2) | 7800 (i4) |
| xen-balloon CPU ticks, all 10 qubes | 54,957 | 6,070 | 56,077 | 55,691 | 5,931 | 56,863 |
| guest pswpin / pswpout, all qubes | 97 / 0 | 18 / 0 | 4 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| guest OOM kills | 0 | 0 | 0 | 0 | 0 | 0 |
| lowest MemAvailable in any qube | 1745 MiB | 2150 MiB | 1820 MiB | 1760 MiB | 2146 MiB | 1840 MiB |
| dom0 lowest MemAvailable / pswpin / pswpout | 2810 MiB / 0 / 0 | 2848 MiB / 0 / 0 | 2844 MiB / 0 / 0 | 2844 MiB / 0 / 0 | 2841 MiB / 0 / 0 | 2841 MiB / 0 / 0 |
| domain events in window / same running set before and after | 0 / yes | 0 / yes | 0 / yes | 0 / yes | 0 / yes | 0 / yes |

The donor-wait row counts warning lines, as the lab's `analyze.py` does. Comparing the requested targets with the ones
written (`kit2/core-extra.py`, `runs/core-extra.txt`), 3, 7, 3 and 2 stock balances were cut short at the wait limit,
and none of the 98 patched ones.

Spread over the windows (min-max):

| | stock, 4 windows | patched, 2 windows | stock / patched |
|---|---|---|---|
| applied balances | 1203-1283 | 49-49 | 24.6-26.2x |
| `memory/target` writes | 13,225-14,108 | 539-539 | 24.5-26.2x |
| memory moved | 915,968-952,352 MiB | 103,346-105,352 MiB | 8.7-9.2x |
| xen-balloon CPU ticks, all qubes | 54,957-56,863 | 5,931-6,070 | 9.1-9.6x |
| xen-balloon CPU ticks, busiest qube | 7291-7800 | 1539-1611 | 4.5-5.1x |
| meminfo reports (input) | 2510-2539 | 843-857 | 2.9-3.0x |
| qmemmand CPU, cgroup (not a claim) | 8.65-8.98 s | 2.80-2.85 s | 3.0-3.2x |

Reading the tables:
- The patched daemon applied 49 balances in each of its two windows, against 1203-1283 for the stock daemon in the four
  windows around them: about 25 times fewer, with the same factor for `memory/target` writes. Stock varied by only
  1.07x between its own four windows, so the drop is not drift.
- The stock daemon could not keep up with the reports. It was busy for all but 0.0-0.6 s of each window, and a report
  written in a window waited a median of 3.6, 17.0, 12.0 and 10.9 s before the daemon handled it (p90 10.7-25.9 s,
  longest 13.3-27.7 s; 4-285 reports were still waiting at T1; `kit2/backlog.py`, `runs/backlog.txt`, method under
  scenario 5). So 1203-1283 is the most stock managed under this load, not what the load asked for, and the factor of
  25 depends on how busy stock was. The patched daemon was idle 92% of each window.
- The patched windows sit exactly at the rate limit. 48 balances fit into 240 s at 5 s spacing, and the gaps were
  5.004-5.005 s (p10 to p90): under this load the timer always had a postponed balance waiting. Each window had one
  extra balance 0.32-0.33 s after a regular one. Its `stat:` line shows Xen free memory below the 50 MiB reserve
  (`xenfree=-13693742`, `16556117`), which the PR still treats as urgent and applies at once, as designed.
- Stock balanced every 0.12 s (median) and wrote all 11 targets every time. It moved 894-930 GiB of targets in 240 s
  (915,968-952,352 MiB), the patched daemon 101-103 GiB (103,346-105,352 MiB).
- The qubes' balloon drivers did about 9 times less work with the patched daemon: the 10 qubes' `xen-balloon` kernel
  threads used 550-569 s of CPU time per 240 s window under stock (more than 2 of the 6 CPUs, as the guest kernels
  account it) and 59-61 s with the patched daemon. Xen's own accounting points the same way: between the `xl list`
  snapshots about 270 s apart around each window, the 10 qubes used 678-691 s of CPU time (2.5 of the 6 CPUs) with
  stock and 105-110 s (0.4 CPUs) with the PR, and dom0 used 53-59 s against 35-37 s (`runs/core-extra.txt`). This
  includes everything the qubes ran, the churn too, and is reported, not claimed.
- The stock daemon's target changes made otherwise idle qubes report memory changes much more often. The churn qubes
  sent the same number of reports in both arms (248-264 each). The idle qubes i4-i7 sent 319-542 reports each in
  every stock window and 12-34 in every patched window, in alternating order. Those extra reports in turn start
  more stock balances. Why i4-i7 react and i1-i3 do not (0-5 reports in all windows) was not investigated.
- Balloons react fast on this hardware: the 0.5 s donor wait was cut short in 2-7 balances per stock window (0-3 of
  them with a warning line) and in none of the 98 patched balances. In the nested lab it fired in 57-100% of balances,
  so that part of the lab result does
  not carry over to bare metal.
- Both versions log the same ERROR "Xen free = ... too small to satisfy assignments!" (from `get_free_xen_mem()`, which
  the PR does not change): 34-44 times per stock window (about 3% of balances) and 2 times per patched window. The
  stricter "below acceptable value" error never appeared, and the 1 s samples of Xen free memory never fell below
  202 MiB. The nested lab logged neither. The lab's `analyze.py` does not match this wording (its error field stays
  0); the counts are from `kit2/errcount.py` (`runs/core-errcount.txt`).
- No qube swapped out (pswpout 0 everywhere; the small pswpin in the first windows is pages swapped out at boot coming
  back), no OOM kill, and every qube kept at least 1745 MiB available (stock) or 2146 MiB (patched). dom0 did not
  swap and kept at least 2810 MiB available.
- qmemmand CPU time fell from 8.65-8.98 s to 2.80-2.85 s per window. That is reported, not claimed: it is one process
  on a host that was otherwise quiet, but no CPU comparison was designed into this test.

Compared with the nested lab (same churn, same PR files, same counting script):

| | nested lab, 16 GiB, 5 balanced domains | bare metal, 32 GiB, 11 balanced domains |
|---|---|---|
| stock balances | 456 and 278 (240 s); 406 and 359 (180 s) | 1203-1283 (240 s) |
| patched balances | 44 (240 s); 35 (180 s) | 49 and 49 (240 s) |
| stock / patched, balances | 6-10x (240 s), 10-12x (180 s) | 25-26x |
| balances that hit the donor-wait timeout | 57-100% | 0-0.25% |

The patched daemon is at its rate limit in both places. Scaled to 240 s, the stock daemon balanced 2.2-4.6 times as
often on bare metal as in the lab (1203-1283 against 278-541), where balloons react at once and more qubes report, so
the measured reduction is larger here than in the lab.

## Scenarios from the real-hardware plan (section 10)

Each scenario ran once per arm on this host, with the same 10 qubes, through the same transient units as the core
A/B (`scen.sh`: arm start, recorder, action script with time marks, journals; `-p LogRateLimitIntervalSec=0` on
the scenario units so that DEBUG output could not be rate-limited). The arm that ran first alternates between
scenarios. Scenarios 9, 5, 7 and 2 ran with the churn load still running; it was then stopped for 1, 8 and 4 (the
"idle system"). Raw: `runs/<scenario>-<arm>/` (`scen.log` with the marks, `rec.txt`, `journal-unit.txt`,
`journal-all.txt`, `availcmp-*.txt`), summaries `scen-summary.json` (`kit2/scenan.py`), and
`runs/scen-checks.txt`, `runs/lag-debug-runs.txt`, `runs/backlog.txt`. Scenario 3 was run later, in a separate session
with its own qubes and several runs per arm; its section is the last one.

| # | scenario | pass rule (section 10) | result |
|---|---|---|---|
| 9 | `systemctl restart` of the daemon while it balances | balancing continues, no leftover timer, no traceback | **pass**, both arms |
| 5 | starts of a 400 MiB PVH qube (10) and an HVM qube with a stubdomain (4) while balances are postponed | as fast as stock; at most one 5 s wait; no repeating timer | **pass**: patched starts equal or faster; the new qube got its target 0.2-0.6 s after its first report |
| 7 | preloaded disposables, `preload-dispvm-max` 2 on default-dvm: preload, use one, refill | same count as stock; avail file within 50 MiB of a recomputation | **pass** for the count (2/2/2 in both arms). Avail file: patched within 50 MiB in 87-90% of samples under churn (largest difference 135-601 MiB) and in all samples on the quiet system; stock in 9-13% and in none (details below) |
| 2 | one qube allocates 3 GiB at 1 GiB/s, 6 times | no more pswpout than stock; no OOM kill | **pass**: patched 0 pages swapped out, stock 1,296,834 pages (4.9 GiB) in 5 of 6 repeats; no OOM in either |
| 1 | idle system, then a Firefox session on a local test page in one qube | target writes and `xen-balloon` ticks clearly below stock; no swap that stock does not have | **pass** (one window per arm, not bracketed) |
| 8 | a qube writes a rising number to `memory/meminfo` 10 times a second | round 3: balance rate equal to scenario 1 | see below |
| 4 | qube shutdown on a quiet system | its memory is handed out within 6 s | **pass**: next balance 3.7-3.9 s after the release, free memory back by the next 1 s sample at 4.3-4.6 s (stock: balance after 3-5 ms, back by the next sample at 0.7-1.1 s). The rule only shows that the timer works |
| 3 | memory short: holding qubes leave about 3, 2 or 0.2 GiB to spare, then one qube grows by 3 GiB (1 GiB at the last level) at 1 GiB/s; 64 repeats, run later | not worse than stock beyond noise (the model's one exception) | not distinguishable from stock with this many runs (permutation p = 0.33 or more for every measure). Equal at level B. Level A: 3 of 32 growths fell short, the three that started with the least spare memory: stock twice (0.6-0.7 s, up to 352 MiB) and patched once (5.5 s, 121 MiB, right after the guests' update check); 1.30 against 5.47 qube-s and 893 against 372 MiB swapped out over 16 repeats. **Level C: one patched growth stalled for 18 s** (65.14 against 46.26 qube-s over 8) after a low-memory decision that stock's code makes the same way. None traces to the rate limit or the changed significance test (details below). Low-memory path entered in all 64 repeats |

### Scenario 9: restart while balancing

Churn running, DEBUG log level. `systemctl restart` of the arm's transient unit 30 s after it started (the stock arm
restarted its stock unit; the stock `qubes-qmemman` service itself was not used, so both arms restart the same kind
of unit).

| | stock | patched |
|---|---|---|
| `systemctl restart` | rc 0, 0.202 s, pid 11104 -> 11392 | rc 0, 0.223 s, pid 11913 -> 11953 |
| first applied balance after the restart | 0.083 s | 0.188 s |
| balances per minute, 20 s before / 45 s after | 323 / 303 | 15 / 23 |
| qmemmand processes 45 s later | 1 | 1 |
| tracebacks or exceptions | 0 | 0 |
| timer runs in the 45 s after the restart | (no timer) | 7 |

After the restart the patched daemon applied the first report of each domain at once (all are "new" to it), then
returned to one balance per 5 s. The old process exits on SIGTERM; its timer thread is a daemon thread and does not
outlive it. Contamination: my fetch of the core windows (16 SSH sessions and `tar` in dom0) ran during the stock
run, 15-60 s after it started; it does not change the pass rule.

### Scenario 5: qube starts while balances are postponed

Churn running, so the patched daemon had a postponed balance pending nearly all the time (1013 "balance postponed"
lines in its run). DEBUG log level. Qubes `perf2bm-qm-s` (PVH, 400 MiB, maxmem 4000) and `perf2bm-qm-h` (HVM with a
stubdomain, 400 MiB), both started and stopped once before the runs. Each cycle: `qvm-start`, 3 s, `qvm-shutdown
--wait`, 3 s.

| | stock | patched |
|---|---|---|
| PVH starts: ok, median (min-max) | 10/10, 6.73 s (6.58-7.27) | 10/10, 6.61 s (6.48-6.75) |
| memory request for the start (`do_balloon` until "client disconnected"), median | 1.30 s | 1.25 s |
| new PVH qube: first target after its first real meminfo report | set in 4 of 10 starts before the qube shut down (0.36-4.40 s); not set in 6 | 10 of 10, 0.21-0.57 s |
| HVM starts: ok, median (min-max) | 4/4, 11.83 s (11.46-12.26) | 4/4, 10.51 s (10.45-10.63) |
| memory request, median | 1.62 s | 1.61 s |
| new HVM qube: first target after its first report | 0 of 4 before shutdown | 4 of 4, 0.32-0.43 s |
| timer runs / of them without an applied balance / longest streak without one | - | 28 / 1 / 1 |
| wait from a report's write until the daemon handled that event (matched in order per qube; lower bound): median, p90, longest; over 1 s | 11.3 s, 33.8 s, 41.5 s; 2244 of 2340 | <0.001 s, 0.24 s, 1.95 s; 34 of 1032 |
| age of the value the daemon read (it reads the current value, so this understates the wait): median, p90; over 1 s | 0.45 s, 1.25 s; 324 of 2310 | 0.001 s, 0.24 s; 28 of 1023 |

- Pass rule: the patched starts were as fast as stock or faster, a new qube was never made to wait for the 5 s
  timer (it got its share 0.2-0.6 s after its first report), and the timer never ran twice in a row without applying
  a balance (28 timer runs, each exactly 5.0 s after the previous applied balance; 27 of them applied one).
- The stock daemon fell behind its xenstore events under this load. It handles every report with a full balance, so
  reports queued up: a report waited a median of 11.3 s before stock handled it, and 2244 of 2340 waited over 1 s. In
  6 of 10 PVH starts and all 4 HVM starts it had not yet read the new qube's first report when the qube shut down
  about 4.5 s later.
- The patched daemon handled a report at once (median under 1 ms). All 34 of its reports that waited over 1 s did so
  while a start's memory request held the daemon's lock (1.26 s median, 1.62 s at most); the longest wait was 1.95 s
  (`runs/backlog.txt`, `runs/lag-debug-runs.txt`).
- The age row is what an earlier version of this report called the delay. The daemon reads a qube's current value
  when it finally handles an event, so a report that waited 20 s still shows a fresh value if the qube wrote again just
  before. It understates the stock wait more than ten times.
- How the wait was matched (`kit2/backlog.py`). At DEBUG level the daemon logs `meminfo_changed()` for every event,
  so per qube the k-th such line after the qube's watch was set up belongs to the k-th write (the first line is the
  event a new watch fires at once). At INFO level every handled event logs one `balance_when_...` line and events are
  handled in the order xenstored delivers them, so the n-th line belongs to the (n - offset)-th write the recorder
  saw. The offset is the only one under which every change in the daemon's view between two applied balances comes
  from a qube whose reports were handled in between: 0 violations, against 629-897 for the neighbouring offset.
  Reports still queued when the journal was saved are left out, so the waits are lower bounds.
- The backlog is not caused by DEBUG logging. At INFO level the stock daemon was just as far behind in the core
  windows (busy for all but 0.0-0.6 s of each, median waits 3.6-17.0 s, see the core result). It applied 299-323
  balances per minute at DEBUG and 301-321 at INFO. One applied balance took 0.11 s (median) at both levels, about
  one 0.1 s donor-wait sleep, and the daemon used 3.5-4.4% of one CPU at DEBUG and 3.6-3.8% at INFO, start-up
  included. The wait was not measured at the default WARNING level. The stock service did run at that level under the
  same churn, in three periods of 17, 20 and 57 s between the test phases. The qubes' balloon threads were as busy then
  as in the INFO windows: 226-238 against 230-238 ticks per second, and 25 with the PR (`runs/backlog.txt`).
- Contamination: two of my SSH sessions in dom0 during the patched run (starts 1 and 8; their start times, 6.63 s and
  6.48 s, are within the run's range).
- Not covered: a PCI qube without meminfo (the host has no qube with a PCI device; sys-net and sys-usb do not exist).

### Scenario 7: preloaded disposables

Churn running, INFO. `qvm-features default-dvm preload-dispvm-max 2`, wait for 2, use one with
`qvm-run --dispvm=default-dvm`, wait for the refill, unset the feature. The avail file
`/var/run/qubes/qmemman-avail-mem` was compared every 0.5 s with a recomputation from xenstore and Xen
(`kit2/availcmp.py`, the installed `algo.mem_info()` on a fresh `SystemState`): 30 s before, 40 s with 2 preloaded,
40 s after the refill. Scenario 4 adds a 25 s comparison on the quiet system.

| | stock | patched |
|---|---|---|
| preloaded after setting the feature | 2 (disp9592, disp6085), "Preloading completed" after 8.9 and 9.8 s | 2 (disp6630, disp5196), after 7.4 and 10.9 s |
| `qvm-run --dispvm` on a preloaded disposable | rc 0, 1.67 s | rc 0, 1.18 s |
| refill | back to 2 | back to 2 |
| "Not preloading ... insufficient memory" | 0 | 0 |
| qubesd "Setting qube memory to pref mem" before pausing each disposable (`do_balloon_dom()`) | skipped 3 of 3: the daemon had not read their first memory report (written 0.57-0.80 s earlier); paused at their initial 400 MiB | done for 2 (0.10 s and 2.14 s), failed for 1 after 3.06 s, holding the daemon's lock all the time; paused at 351, 345 and 343 MiB |
| warnings from that step | none | qmemmand 1 ("slow transfer speed of 0MiB/s on the last second"), qubesd 1 ("Failed to set memory") |
| "Preloading completed" after "Preload startup completed" | 0.05-0.44 s | 0.12, 2.17 and 3.13 s |
| after unsetting the feature: preloaded / disposables still running | 0 / 0 | 0 / 0 |
| avail file minus recomputation under churn: median / p90 / max of the absolute difference | 222-245 / 570-621 / 864-1265 MiB | 16 / 57-92 / 135-601 MiB |
| samples within 50 MiB, under churn | 9-13% | 87-90% |
| quiet system (scenario 4), 50 samples | constant 96 MiB | constant 19 MiB |

- The preload count was the same in both arms, and nothing was skipped for lack of memory. The arms did not do the
  same work, though.
- Before pausing a preloaded disposable, qubesd asks qmemmand to shrink it to its preferred memory (`do_balloon_dom()`,
  which the PR does not change). The request succeeds once the qube is within 1.1 times that goal. After 3 s it fails
  if the qube shrank by less than 100 MiB in the last second. The daemon holds its global lock for the whole request,
  so no balance and no other memory request runs meanwhile.
  - Stock skipped all three requests ("meminfo was not reported back, skipping ballooning"). Because of its backlog it
    had not read the disposables' first memory report yet, so its preloads were paused at their initial 400 MiB.
  - The patched daemon had read those reports and had given each new disposable its share at once: targets of
    1678-1692 MiB, set 0.26 s, 0.28 s and 4 ms before qubesd's requests. The 1 s samples never showed a qube above
    its initial 400 MiB. The first two requests shrank the qubes to 351 and 345 MiB in 0.10 s and 2.14 s.
  - The third request, for the refill disposable disp2279 (domid 56), held the lock 3.06 s. The qube stopped at
    343 MiB, above its goal of 309 MiB (1.1 times a preferred memory of 280.6 MiB, computed from its first report of
    215 MiB used). The daemon logged the WARNING "slow transfer speed of 0MiB/s on the last second", qubesd logged
    "Failed to set memory", and qubesd paused the qube anyway. The goal could not follow the qube's second report
    (259 MiB used, written 0.07 s into the request), because the daemon reads no reports while a request holds the
    lock (`runs/s7-patched/journal-unit.txt` 3825.816-3828.875, `journal-all.txt` 3828.876).
- The recomputation cannot see the daemon's internal per-domain state. On the quiet system it differed from the
  patched file by a constant 19 MiB, about the 16 MiB that `mem_set()` subtracts from one domain's target, so a small
  constant offset is part of the method. Stock's constant 96 MiB fits the PR's description (stock rewrites the file
  only after an applied balance, so later small changes are not in it), but that cause is inferred, not traced.
- Under churn the stock file was far from the current state most of the time although it was rewritten every
  0.1 s: stock computes it from reports it read late (scenario 5). The patched file tracked the state within
  50 MiB in about 9 of 10 samples.

### Scenario 2: one qube grows by 3 GiB quickly

Churn running, INFO. In `perf2bm-qm-i1` (target about 2.4 GiB before each repeat), `grow3g.py` allocates 3 GiB in
64 MiB chunks paced at 1 GiB/s with every page touched, holds it 5 s and frees it; 20 s between repeats. The patched
arm ran first. pswpin/pswpout/oom_kill are the qube's `/proc/vmstat` deltas (pages of 4 KiB; the qube swaps to a
340 MiB zram device and a 1 GiB disk partition).

| repeat | stock: alloc time, pswpout, i1's highest target | patched: alloc time, pswpout, i1's highest target |
|---|---|---|
| 1 | 3.00 s, 115,938, 3984 MiB | 3.00 s, 0, 3984 MiB |
| 2 | 3.19 s, 286,574, 3984 MiB | 3.00 s, 0, 3984 MiB |
| 3 | 3.51 s, 297,171, 2455 MiB | 3.00 s, 0, 3984 MiB |
| 4 | 3.12 s, 302,353, 2518 MiB | 3.00 s, 0, 3984 MiB |
| 5 | 3.43 s, 294,798, 2488 MiB | 3.00 s, 0, 3984 MiB |
| 6 | 3.00 s, 0, 3984 MiB | 3.00 s, 0, 3984 MiB |
| total | pswpout 1,296,834 (4.9 GiB), pswpin 866, OOM kills 0 | pswpout 0, pswpin 0, OOM kills 0 |
| balances per repeat, from the call that starts the allocation until it returned after the 5 s hold (8.5-9.2 s) / until the next repeat started (28.5-29.3 s) | 42-61 / 145-157 | 2-3 / 6-7 |
| i1's target at maxmem after its reported growth passed 300 MiB (repeats 1-6) | 2.15 s, 7.12 s, never, never, never, 0.65 s | 0.25, 0.42, 0.53, 0.22, 0.31, 0.42 s |

- Pass rule met: no swap-out at all with the patched daemon, against 4.9 GiB swapped out in 5 of 6 stock repeats.
  No OOM kill and no "out of memory" in `dmesg` in either arm.
- Why stock swapped (repeat 3, `runs/s2-stock`): i1 reported its growth every 0.1 s (449 MiB at +0.4 s, 3439 MiB at
  +3.8 s), but the stock daemon's own view of i1 in its `stat:` lines stayed at 351 MiB for the whole 9.2 s. It kept
  balancing about 5 times a second with i1's old value and set i1's target to 2.3-2.4 GiB each time, so the qube had
  to swap. In repeat 6 the daemon got to i1's reports 0.75 s after the first one, read i1's newest value then
  (1141 MiB, written 0.04 s earlier) and raised the target to 3984 MiB 0.21 s later, 0.65 s after the growth passed
  300 MiB; nothing was swapped. The patched daemon raised the target to 3984 MiB 0.22-0.53 s after the reported
  growth passed 300 MiB, in every repeat (`runs/s2-delay.txt`, `kit2/s2-delay.py`). The stock delays line up with the
  swap-out per repeat.
- In this run a report written during a repeat waited a median of 2.3 s before the stock daemon handled it at repeat 1,
  5.7 s at repeat 2, 9.9-13.9 s at repeats 3 to 5 and 0.7 s at repeat 6 (up to 15.5 s; `runs/backlog.txt`). That
  matches the delays in the table: at repeats 3 to 5 the qube had freed the memory before stock read its growth.
- This is the same backlog as in scenario 5, here at INFO log level (the default is WARNING).

### Scenario 1: idle system, then a Firefox session on a local test page

Churn stopped just before; INFO. After the 30 s warm-up: 120 s with nothing started ("idle"), then Firefox 162 in
`perf2bm-qm-i2` on its own profile showing a local page (`kit2/load.html`: a fixed, seeded sequence of 20-150 MB
buffers, at most 4 alive, canvas drawing and DOM churn every 1.5 s for 170 s; no network), 180 s ("Firefox"), then
Firefox closed. Firefox had been run once before the arms to create its profile. The stock arm ran first, right
after the busy phase A; one window per arm (the plan's stock windows on both sides were not run).

| | stock idle 120 s | patched idle 120 s | stock Firefox 180 s | patched Firefox 180 s |
|---|---|---|---|---|
| applied balances | 470 | 1 | 876 | 2 |
| `memory/target` writes | 5162 | 11 | 9638 | 22 |
| meminfo reports | 632 (i4 175, i5 166, i6 147, i7 144) | 1 (i5) | 1357 | 133 |
| xen-balloon CPU ticks, all qubes / busiest qube | 19,468 / 3292 (i5) | 21 / 10 (i5) | 34,847 / 5901 (i4) | 83 / 37 (i2) |
| guest pswpin / pswpout, all qubes | 0 / 0 | 0 / 0 | 4 / 0 | 0 / 0 |
| lowest MemAvailable in i2 (the Firefox qube) | 2086 MiB | 2524 MiB | 2290 MiB | 2382 MiB |

- Pass rule met: with the patched daemon the target writes and balloon ticks were far below stock in both phases, and
  there was no swap-out in either arm (stock had 4 pages swapped in). The ratio in this run (420-927 times) is not a
  general idle-system gain: the stock arm started while the system was still in the loop described next, left over
  from the churn, and a stock daemon that took over an already settled system was quiet too (scenarios 8 and 4).
- The stock daemon did not settle in the 5.5 minutes watched after the churn stopped (one run). The idle qubes i4-i7
  kept reporting one to two times a second each (144-175 reports each in the 120 s idle phase), and the daemon kept
  balancing 4-5 times a second (238, 235 and 291 per minute in the warm-up, idle and Firefox phases), as in the core
  windows. With the patched daemon the same system went quiet (1 report, 1 balance in 120 s).
- This loop needs a start: in scenarios 8 and 4 the stock daemon took over a system that the patched daemon had
  already settled, and it stayed quiet there (scenario 4 stock: 24 balances in 204 s, around the shutdowns and
  starts). Why i4-i7 react and i1-i3 do not was not traced. What was seen: in a stock core window, i4's MemTotal moved
  between 2262 and 3924 MiB and its MemTotal minus MemAvailable between 302 and 662 MiB, while i1 stayed at 252-253 MiB
  with MemTotal between 2066 and 2478 MiB. At the end of the test both qubes had all 32 memory blocks (128 MiB each)
  online, so blocks being added and removed is not the explanation; i4 held more page cache (277 MiB against 68 MiB)
  and had a larger `min_free_kbytes` (7737 against 2350) (`raw/*-12-probe-i1-i4.txt`).
- dom0's `cron.daily` (lvm-cleanup, qubes-dom0-updates) ran 5 s into the stock idle phase; dom0 sent no meminfo
  report in that phase.

### Scenario 4: qube shutdown on a quiet system

Churn stopped; INFO. 25 s of avail-file comparison, then 3 times: `qvm-shutdown --wait perf2bm-qm-i6`, 25 s,
`qvm-start perf2bm-qm-i6`, 30 s. "Handed out" = Xen free memory back within 256 MiB of its value before the
shutdown (1 s samples), and the first balance after `@releaseDomain`.

| | stock | patched |
|---|---|---|
| `qvm-shutdown --wait` | 2.15-2.22 s | 2.26-2.32 s |
| first balance after `@releaseDomain` | 0.003-0.005 s | 3.75-3.89 s |
| Xen free memory back within 256 MiB (1 s samples; in 2 of 3 stock shutdowns the freed memory was never seen as free) | 0.7-1.1 s | 4.3-4.6 s |
| peak Xen free memory after the release (1 s samples) | 273-1673 MiB | 2589-2611 MiB |
| previous balance before the release | 1.14-1.24 s before | 1.11-1.26 s before |
| `qvm-start` of i6 afterwards | 6.63-6.89 s | 6.48-6.98 s |

- Pass rule met: the next balance came 3.75-3.89 s after the release, and Xen free memory was back at its old level
  at the next 1 s sample (4.3-4.6 s), within 6 s. The 6 s limit is the PR's own 5 s interval plus a margin, so meeting
  it only shows that the timer works. Nothing was measured during the wait (the next start came 25 s later), so what
  the wait costs a user is not shown either way.
- It is 3.7-3.9 s later than stock by design: a balance had run 1.1-1.3 s before the release (during the qube's own
  shutdown), and the next balance came exactly 5 s after it (`runs/scen-checks.txt`: "previous + 5 s" = 3.74-3.89 s,
  next balance 3.75-3.89 s).
- Carry-over from scenario 8: i7 (domid 11) still had the fake value that phase B's stock rising-writer run left in
  its `memory/meminfo` (370,250,100 KiB, about 353 GiB). Nothing rewrote it; the recorder saw no meminfo event from i7
  in either scenario 4 run. Both daemons therefore saw i7 as wanting its full maxmem (`pref=4194304000` in their
  `stat:` lines) and kept it at 3984 MiB. The memory i6 freed (2491-2613 MiB per shutdown) went to 8 qubes instead
  of 9, and the 25 s avail-file comparison ran in that state too. Both arms ran from the same state, so the comparison
  between them holds; scenario 4 was not re-run.
- dom0's hourly cron (stock run) and `cron.weekly` (patched run) started during the runs, outside the shutdowns.


### Scenario 8: a qube writes a rising number to `memory/meminfo`

Churn stopped (idle system); INFO. In i7, `qubes-meminfo-writer` was stopped, `risingwriter.py` wrote a value
301 MiB above the previous one 10 times a second for 60 s (the plan's "counter" case), and the writer service was
started again. For the runs below, i7 was booted fresh right before each arm, so both start from a real value.

| | stock | patched | patched, first run (phase B) |
|---|---|---|---|
| writes in 60 s, first and last value | 600, 347 MiB to 177 GiB | 600, 331 MiB to 177 GiB | 600, 372 MiB to 177 GiB |
| applied balances during the 60 s | 2 (at the 1st and 9th write) | 1 (at the 1st write) | 1 |
| `memory/target` writes during the 60 s | 22 | 11 | 11 |
| balances in the 30 s after | 0 | 0 | 0 |

- Pass rule (round 3: rate equal to scenario 1) met: 1 balance per minute under the writer, against 0.5-0.7 per minute
  in scenario 1's idle and Firefox phases. The growth rule fired once; after that the qube's target was at maxmem,
  where reported growth no longer counts.
- On this idle system the stock daemon balanced only twice as well: once the reported value passed the qube's
  maxmem, its preferred memory stopped changing. So this case does not separate the two versions here. The model's
  difference needs honest churn at the same time, which was not run as a separate case.
- The phase-B stock run (`runs/s8-stock`) is not used. It started with i7's `memory/meminfo` still at the patched
  run's last value (177 GiB), because the restarted meminfo-writer did not rewrite it within the next 2 minutes. Both
  arms were therefore run again after a fresh boot of i7 (`runs/s8b-*`, `runs/phaseC.log`).
- Contamination: one of my SSH logins reached dom0 14 s into the stock writer phase. It caused one dom0 meminfo report
  but neither of the two balances, which came at the 1st and 9th write. dom0's `cron.monthly` started in the same
  window.

### Scenario 3: memory short

Run in a separate session from 15:19 to 16:14 UTC, after the GUI test had restored the host. In short: both versions
ran qmemman's low-memory path (`balance_when_low_on_mem`) in all 64 growth repeats. At level B, where about 1 GiB of
the growing qube's use could not be served, they left it equally short. At level A, 3 of the 32 growths fell short at
all, the three that started with the least spare memory: two with stock (0.6-0.7 s, 314-352 MiB) and one with the PR
(5.5 s, 121 MiB), right after the guests' update check had raised the use of two holders. Over 16 repeats each that
is 1.30 against 5.47 qube-seconds, and 893 against 372 MiB swapped out. **At level C one of the 8 patched growths
stalled for 18 s** (65.14 against 46.26 qube-seconds over 8 repeats). None of the four repeats traces to the PR's rate
limit or to its changed significance test (details below). Per growth, the median time below demand was the same in
both arms at levels A and B (0 and 6.08 s) and 0.05 s apart at level C (5.77 and 5.82 s). With 4 runs per arm at
level A and 2 at levels B and C, none of these differences can be told from chance: permutation tests give p = 0.33
or more for every measure (`kit2/s3review.py`, `runs/s3review.txt`). The model's exception, an extra 0.6 s at most
15 MiB over 8 runs, is far below the spread between repeats here, so this run can neither confirm nor rule it out.

Setup:
- Before the start only dom0 ran, the stock daemon and its files had their original sha256, and `check-upgrade` with
  security-testing found nothing newer (`raw/151918-s3-00-precheck.txt`). The versions were those in "Machine and
  versions".
- Ten new throwaway qubes from fedora-44-xfce: the grower `g` and the holders `h1`-`h9` (PVH, 400 MiB initial memory,
  maxmem 4000 MiB, 2 vCPUs, no network, guest sampler running). Each has 1364 MiB of swap: 340 MiB of zram, used
  first, and 1 GiB on disk. The overlay files, the transient-unit method and the INFO log level were those of the main
  run; there was no churn load (`raw/151942-s3-01-setup.txt`).
- Memory was made short by holding it. Each holder allocated a fixed amount, touched every page and kept it
  (`kit2/hold.py`). `kit2/calib.py` chose the amount so that the daemon's spare memory with the grower idle reached a
  target. Spare memory here is `total_available_mem` as `availcmp.py` recomputes it from the daemon's inputs: what the
  daemon can hand out before some qube drops below its preferred memory.

| level | held per holder | spare memory before the runs | growth in the grower | runs, in order | repeats per arm |
|---|---|---|---|---|---|
| A | 1887 MiB | 3076 MiB before series A, 3139 MiB before series A2 | 3 GiB at 1 GiB/s, held 5 s (`grow3g.py`, as in scenario 2) | series A: stock, patched, stock, patched; then series A2: patched, stock, patched, stock | 16 |
| B | 1978 MiB | 2008 MiB | the same | stock, patched, stock, patched | 8 |
| C | 2130 MiB | 188-229 MiB | 1 GiB at 1 GiB/s, held 5 s (`grow.py`) | stock, patched, stock, patched | 8 |

- Before each growth the daemon's own figure (`total_available_mem` in its last enough-memory line) was
  2902-3224 MiB at level A (2902-3207 MiB in series A, 3110-3224 MiB in series A2), 2013-2120 MiB at level B and
  259-268 MiB at level C (`runs/s3review.txt`).
- Each run started the arm's daemon in a transient unit, waited 20 s, and ran 4 growths 20 s apart. The recorder
  sampled Xen's memory of each qube every 0.1 s and logged every xenstore meminfo and target write (`kit2/phaseS3.sh`,
  `act-s3.sh`, `act-s3c.sh`, `runs/phaseS3-*.log`). At level A the grower's peak use (3429-3445 MiB) was about what
  qmemman could give it without taking a holder below its preferred memory; at level B about 1 GiB of it could not be
  served that way. Level C is the closest this host gets to the model's overcommitted case: almost nothing to spare at
  rest and 1 GiB more in 1 s. A real 8 GiB machine was not
  tested, because limiting Xen's memory needs GRUB changes, which the rules for this shared server did not allow.
- Each repeat is scored from its start to 10 s after its end (`kit2/s3an.py`, `runs/s3an-all.txt`; spreads per arm
  from `kit2/s3sum.py`, `runs/s3sum.txt`):
  - low-memory path: the daemon's `balance_when_low_on_mem(` lines;
  - below demand: a qube counts as below demand while the used memory it last reported (meminfo-writer's figure,
    which includes swap) is above the memory Xen gives it, summed over the 0.1 s samples. This is as close as the logs
    come to the model's "qube-s with memory < demand". It misses shortfalls under about 50 MiB, the memory a qube's
    kernel keeps outside its MemTotal;
  - swap and OOM kills: the grower's `pswpin`, `pswpout` and `oom_kill` from /proc/vmstat around each growth and OOM
    lines in its dmesg, and every qube's counters over each run from the guest samplers (`runs/guest-s3`);
  - applied balances (`stat: xenfree=` lines), `memory/target` writes, warnings and tracebacks.

| | A stock | A patched | B stock | B patched | C stock | C patched |
|---|---|---|---|---|---|---|
| repeats (runs) | 16 (4) | 16 (4) | 8 (2) | 8 (2) | 8 (2) | 8 (2) |
| `balance_when_low_on_mem` lines per repeat | 7-9 | 6-15 | 16-19 | 16-18 | 9-10 | 9-10 |
| applied balances per repeat | 26-35 | 24-28 | 18-23 | 17-22 | 3-4 | 2-4 |
| `memory/target` writes per repeat | 276-375 | 254-308 | 168-253 | 187-226 | 23-34 | 22-44 |
| grower's peak allocation (its peak reported use) | 3465-3648 MiB (3429-3439) | 3314-3659 MiB (3434-3445) | 2370-2536 MiB (3443-3446) | 2406-2539 MiB (3439-3445) | 625-709 MiB (1391-1395) | 583-709 MiB (1393-1397) |
| repeats with a qube below demand | 2 of 16 | 1 of 16 | 8 of 8 | 8 of 8 | 8 of 8 | 8 of 8 |
| time below demand per repeat (median) | 0-0.70 s (0) | 0-5.47 s (0) | 5.97-6.89 s (6.08) | 5.97-6.17 s (6.08) | 5.67-5.97 s (5.77) | 5.77-24.45 s (5.82) |
| time below demand, all repeats | 1.30 qube-s | 5.47 qube-s | 49.51 qube-s | 48.67 qube-s | 46.26 qube-s | 65.14 qube-s |
| largest shortfall per repeat | 0-352 MiB | 0-121 MiB | 908-1074 MiB | 904-1039 MiB | 686-769 MiB | 685-811 MiB |
| grower's swap-out, all repeats (per repeat) | 893 MiB (0-445) | 372 MiB (0-144) | 7893 MiB (913-1082) | 7750 MiB (900-1046) | 5589 MiB (658-758) | 5665 MiB (660-781) |
| grower's allocation time | 3.00 s | 3.00 s | 3.00-3.25 s | 3.00-3.06 s | 1.00-1.06 s | 1.00-1.04 s, and 19.72 s once |
| longest pause between handled reports while the grower grew | 0.10-0.62 s | 0.12 s | 0.10-0.51 s | 0.10-0.13 s | 0.10 s | 0.10 s, and 17.9 s once |
| OOM kills, tracebacks, warnings | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |
| "Xen free ... too small" lines per repeat | 0-7 | 0-2 | 0-10 | 0-1 | 0 | 0-2 |

- **Both versions entered the low-memory path in every repeat**, the path that the main run never reached. At
  levels B and C they entered it before the growing qube fell short in 30 of 32 repeats, 0.50-0.64 s before at level
  B and 0.10-0.20 s before at level C. The two exceptions are stock repeats: in s3B-3-stock, repeat 1, the shortfall
  began 1.05 s earlier, during a 0.51 s wait inside one balance, and in s3C-3-stock, repeat 1, 0.09 s earlier
  (`runs/s3review.txt`). At level A the two stock shortfalls were over before the path was entered (see below). No
  qube had an OOM kill, the holders swapped nothing out (guest samplers), and neither daemon logged a traceback or a
  warning other than the "Xen free ... too small" line both versions have.
- **Level B: equal.** About 0.9-1.1 GiB of the grower's use could not be served, and both versions left it short by
  the same amount. The time is the same by design: it is set by the 5 s hold. The memory was on the host: the nine
  holders' preferred memory, 1.3 times their reported use, was 6.2 GiB above that use. Neither version takes a qube
  below its preferred memory, so the shortfall comes from that rule, which the PR does not change.
- **What the code says about the low-memory path.** The rate limit cannot act there: `postpone_balance()` returns
  False when `total_available_mem <= 0`, and `algo.balance()` takes `balance_when_low_on_mem()` on that same
  condition. A low-memory request is still applied only if it is urgent or significant, and the PR changed the
  significance test (`abs(total_mem_change)` in place of `abs(xenfree - XEN_FREE_MEM_LEFT)`). Replayed on the daemon's
  own state, the two tests agree on 678 of the 692 low-memory decisions of the 16 runs (`runs/s3review.txt`: the 56
  applied decisions from their logged requests, the 636 dropped ones rebuilt; an independent exact replay written for
  the review of this section, kept unchanged as `kit2/fs3_replay.py`, gives the same counts in `runs/fs3_replay.out`).
  In the other 14 the PR's test applies a request that only takes the donors' excess back, and stock's drops it (see
  level C below). So equal outcomes at levels B and C are a measured result, not something the code guarantees.
- **Level A: one patched repeat fell short, right after the guests' update check.** In s3A-2-patched, repeat 2, the
  grower's allocation stopped at 3314 MiB, 121 MiB under its use, for the whole 5 s hold, and it swapped out 144 MiB.
  The daemon handled every report within 0.12 s while the grower grew. When the daemon switched to the low-memory
  path, h8 and h9 had reported more used memory than in five other repeats checked (preferred memory 3071 and 3007
  MiB, against 2910-2944 MiB; their swap was the same), so the other qubes held 170-330 MiB more and the grower's
  share stopped lower (`kit2/s3detail.py`, `runs/s3detail.txt`). The cause is the template's update check, which runs
  5 minutes after a qube boots (`qubes-update-check.timer`, `OnBootSec=5min`) and reports to dom0 with a
  `qubes.NotifyUpdates` call. The ten qubes had been booted 6.0-6.6 s apart, and dom0's journal shows their calls
  5.8-7.6 s apart, at an uptime of 307-308 s (`runs/s3contam.txt`, `runs/s3review.txt`): g and h1 after the last
  scored window of s3A-1-stock, h2-h4 before repeat 1 of s3A-2-patched, h5-h7 inside the scored window of its repeat
  1, and h8 and h9 9.0 and 1.4 s before its repeat 2 began. In the last 0.4-1.1 s before each call the qube's reported
  use rose by 130-194 MiB. When the daemon switched to the low-memory path in repeat 2, h1-h7 were back within 6 MiB
  of their use before the check, and h8 and h9 were still 90 and 64 MiB above it. The daemon's spare memory before
  that repeat was 2902 MiB, the lowest of the 32 level A repeats (the others: 3045-3224 MiB). No other run had such a
  call. Most of the 5.47 s below demand came in the hold, after the switch to the low-memory path at +2.45 s (+3.17 to
  +8.34 s, up to 121 MiB); 0.2 s came in the ramp at +0.44 s (up to 62 MiB), while the daemon was handling every
  report within 0.12 s. So this repeat did not face the same pressure as the others, and its shortfall says nothing
  about either version.
- **Level A: two stock repeats fell short, during a wait inside one balance.** In s3A-1-stock, repeat 3, and
  s3A-3-stock, repeat 4, the stock daemon spent 0.62 and 0.51 s inside one balance, in the loop of `do_balance()` that
  waits for enough free Xen memory before it sets the next target (tries of 0.1 s), while the grower sent 5-6 reports
  that had to wait. The grower fell 314-352 MiB behind its use for 0.6-0.7 s and swapped out 401-445 MiB. Stock spent
  0.5 s or more in that loop during a growth in 3 of its 32 repeats, the patched daemon in none (`kit2/s3cases.py`,
  `runs/s3cases.txt`). The loop is the same code in both versions. Both shortfalls were over before the daemon entered
  the low-memory path: +1.19 to +1.79 s and +1.05 to +1.56 s, against the first low-memory line at +2.56 and +2.67 s
  (`runs/s3review.txt`).
- **Level A as a whole.** The three repeats that fell short are the three that started with the least spare memory
  (2902, 3045 and 3089 MiB; the other 29 had 3096-3224 MiB), and all three came in series A, which ran stock first.
  Series A2, with the PR first, had no shortfall in either arm and swapped out 8 MiB with stock and 95 MiB with the
  PR over 8 repeats each. By time below demand the PR's arm is behind (5.47 against 1.30 qube-seconds), by the deepest
  shortfall and by swap-out stock is (352 against 121 MiB, 893 against 372 MiB). None of the three differences can be
  told from chance (p = 0.43-1.0). The number of applied balances differs as the PR intends: a median of 26 per
  repeat with the PR against 31.5.
- **Level C: one patched growth stalled.** The other 7 patched repeats equal stock's 8 (5.77-5.87 s below demand and
  685-741 MiB short, against 5.67-5.97 s and 686-769 MiB). In s3C-4-patched, repeat 3, the growth stalled: the grower
  needed 19.7 s instead of about 1 s to allocate its 1 GiB and was below demand for 24.5 s (`kit2/s3trace.py`,
  `runs/s3trace-C4p-r3.txt`):
  - At +0.35 s a balance raised the grower to 583 MiB and left three holders 10.07-10.09 MiB above their preferred
    memory, just over the 10 MiB line at which `balance_when_low_on_mem()` counts a qube as a donor.
  - At +0.45 and +0.55 s the daemon took the low-memory path. That function takes each donor's excess off the memory
    it gives to the qubes that need memory (`squeezed_mem -= avail` in `algo.py`), so the grower's share fell from
    31.3 MiB to 1.1 MiB. A request that small is not applied by either version, and nothing was applied.
  - The grower then sat at 583 MiB with 1 MiB free for 18 s, sent no memory report and swapped nothing. Then it
    swapped out about 780 MiB within 2 s and finished. Why its kernel stalled instead of swapping at once was not
    traced.
  - Neither the PR's rate limit nor its changed significance test played a part. The balance at +0.35 s was urgent
    (the grower was below its preferred memory), and stock applies such a balance too. At the next 0.1 s sample every
    domain's allocation had reached its new target (the recorder's figure is 16 MiB under the target for every
    domain, as at rest). A replay of the logged state through the installed `algo.py` and both versions' checks
    (`kit2/s3replay.py`, `runs/s3replay.txt`) rejects the request at +0.45 s in both versions: 63.3 MiB by stock's
    test and 60.5 MiB by the PR's, against 150 MiB, and not urgent (1.1 MiB for a qube below its preferred memory,
    against 15 MiB). All ten low-memory decisions of this repeat come out the same in both versions
    (`runs/s3review.txt`).
  - In s3C-1-stock, repeat 4, the grower's first report was 467 MiB, 8 MiB more than in the stalled repeat. The first
    balance left every holder under the line (the highest 1.0 MiB under it), the grower got 31.3 MiB, and the replay
    accepts that request in both versions.
  - The first low-memory decision of a growth was dropped equally often in both arms, in 9 of 32 repeats each. Holders
    were over the donor line at that decision in five repeats (`runs/s3cases.txt`). In three, all patched
    (s3A2-1-patched repeats 1 and 4, s3B-2-patched repeat 2), all nine holders were over it. The request then only
    takes their excess back (90-104 MiB), and the patched daemon applied it. Stock's significance test drops such a
    request (122-136 MiB against its 150 MiB threshold). That happened in s3A2-4-stock, repeat 3: nine holders over
    the line, and the request dropped nine times in a row, from +2.5 s until the hold ended. The grower's allocation
    peaked 28 MiB above its use there, and it did not swap. In the stalled repeat three holders were over the line,
    the request moved 31 MiB, and both tests drop it. Only there did the guest stall.
  - A stock repeat missed the same state narrowly. In s3C-3-stock, repeat 2, the grower's first two reports were
    460.1 and 558.4 MiB, against 459.3 and 559.7 MiB in the stalled repeat. The first balance left the highest holder
    16 KiB under the donor line, and the second report left 1.2 MiB to spare (`total_available_mem=1261602`), so the
    daemon stayed on the enough-memory path once more.
  - Whether `balance_when_low_on_mem()` should subtract the donors' excess is a question for upstream; both versions
    have that code.
- **The model's exception.** It is an extra 0.6 s at most 15 MiB over 8 runs, on a machine where every qube is below
  its preferred memory most of the time and the other qubes keep changing their use. In the model the rate limit
  causes it. Here the holders' own use did not change, apart from the update check in s3A-2-patched. At level C the
  other qubes sent no report at all. At levels A and B dom0 and the holders sent 2-28 reports per repeat. Repeats of
  the same arm differ by up to 0.9 s and 170 MiB, and the method misses shortfalls under about 50 MiB. The rate limit
  also had little to act on. At levels B and C, from the start of each growth to the end of its 5 s hold, the patched
  daemon applied 150 of its 152 enough-memory decisions; the other two were under the significance threshold, and the
  rate limit postponed none of the 366 decisions it took in those spans (`runs/s3review.txt`, `runs/fs3_replay.out`).
  The limit cannot postpone a low-memory decision at all. So an effect of that size can neither be confirmed nor ruled
  out. While the grower grew, the patched daemon never paused 0.4 s or more between handled reports, except in the
  stalled repeat, where no reports came.
- **Contamination.** One of my SSH logins (the check for the end of level B) reached dom0 121 s into s3B-4-patched,
  inside its repeat 4. That repeat (6.07 s, 904 MiB, 900 MiB swapped out) lies within the other patched repeats;
  without it level B patched is 5.97-6.17 s and 42.60 qube-s over 7 repeats. No other login and no cron job fell
  inside any scored window (`kit2/s3contam.py`, `runs/s3contam.txt`); my launch login for level A came 1.3 s before
  the first daemon was armed. The script now also lists qrexec calls from the qubes. The only ones are the guests'
  update-check calls: 8 in s3A-2-patched, 3 of them inside the scored window of repeat 1, and 2 after the last window
  of s3A-1-stock; see level A above. The rise in use that comes with each call starts 0.4-1.1 s before it, so no
  other scored window was touched.
- **Not run: the model's second exception** (maxmem raised from 1500 to 8000 MiB when a growth starts). On 4.3.53,
  `qvm-prefs maxmem` alone does not reach qmemman on a running qube. qmemman reads a qube's maximum from xenstore
  `memory/hotplug-max` (or `static-max`) at every balance. 4.3.53's qubesd writes `hotplug-max` in
  `create_qdb_entries()`, which runs when the qube starts and when the netvm of a running qube is set
  (`on_property_set_netvm()` in `qubes/vm/mix/net.py`). In the setup check, `qvm-prefs perf2bm-qm-g maxmem 8000`
  returned 0 and the property changed, but `hotplug-max` stayed at 4096000 KiB (`raw/151942-s3-01-setup.txt`). A netvm
  change after it, or a `xenstore-write` in dom0, would have delivered the new maximum. Neither was tried; the host
  has no NetVM. On `main`, where the PR is aimed, qubesd writes `hotplug-max` as soon as `maxmem` is set on a running
  qube with memory hotplug (`on_property_set_maxmem()`, commit 31a76356 of June 2026), and qmemman uses the new
  maximum from its next balance. So the case can happen there with a plain `qvm-prefs`. It was run later on the same
  host as scenario 3b, with the new maximum written to xenstore in dom0: see [`s3b/RESULTS-3b.md`](s3b/RESULTS-3b.md).
  Its rerun, with the grower's swap emptied before every repeat and the PR's raised-maximum rule as a third arm, is
  in [`s3b-rerun/RESULTS.md`](s3b-rerun/RESULTS.md). Over 16 repeats per version the qube fell below its reported use
  16 times with the PR alone, once with the rule and twice with stock.

## Not run, and why

| # | scenario | why not |
|---|---|---|
| 3, two parts | the growth on a real 8 GiB machine; maxmem raised from 1500 to 8000 MiB when a growth starts (the model's second exception) | An 8 GiB limit needs Xen or GRUB changes, which the rules for this shared server did not allow, so memory was made short with holding qubes on the 32 GiB host instead (scenario 3). The maxmem case was run later as scenario 3b, with the new maximum written to xenstore in dom0 as `main` does on a live `qvm-prefs maxmem`: see [`s3b/RESULTS-3b.md`](s3b/RESULTS-3b.md). |
| 6 | a start that fails after memory was granted | Not scripted in this test run. It did not need a broken volume: asking qmemmand for memory over `/var/run/qubes/qmemman.sock` and disconnecting without creating a domain takes the same path. With a fake Xen and clock, the unit test `TC_40 test_001_stale_refresh_flag_after_failed_start` covers it: the postponed balance hands the memory out and no timer is left (`TC_30 test_003` and `TC_40 test_002` cover the refresh flag). |
| 10 | 24 h of normal use with the debug log on | It does not fit a 2.5-hour test run on a host shared with other tests. |
| 9, suspend part | suspend and resume | The server board has no S3 suspend. The restart part was run. |
| 5, PCI part | a PCI qube without meminfo | No qube with a PCI device exists on this host (no sys-net or sys-usb). |

After checking the code and the unit tests, I think none of these blocks marking PR #1006 ready for review, provided its
text lists them as untested on real hardware and quotes scenario 3 as measured, including the two patched repeats that
came out worse and their causes.

## Contamination checks

- Core windows: the same set of running qubes before and after every window, and no domain created or destroyed
  inside one. The only non-qmemman journal lines in the windows were these:
  - NetworkManager retrying DHCP on the unused second port every 45 s (60-72 lines in every window).
  - The 10 qubes' one-time update-check call to dom0, 134-190 s into the first window.
  - The teardown of my SSH check session at T0+0.2 s of the second window. The check itself ran 10 s before that
    window's T0.
  - dom0's hourly cron in the third window.
- journald dropped nothing from the daemons. All 26 "suppressed" lines of the boot are the kernel's audit printk
  limiter. Target writes seen by the xenstore watch equal the daemon's `mem-set` lines in all 6 windows
  (`runs/core-table.md`).
- Scenario runs (`runs/scen-checks.txt`):
  - My SSH sessions: 16 logins during the stock restart run (the fetch of the core windows), 2 during the patched
    start run, and 1 during the stock rising-writer run. Their effect is discussed in each section.
  - dom0 cron: `cron.daily` 5 s into scenario 1's stock idle phase, the hourly cron in scenario 4 stock,
    `cron.weekly` in scenario 4 patched, and `cron.monthly` in scenario 8 stock.
  - State carried over: i7's fake memory report from scenario 8 into both scenario 4 arms (see scenario 4).
- Nobody else used the host during the test: `qvm-ls --running` showed only dom0 before the first qube was created
  (`raw/113830-00-precheck.txt`).
- Scenario 3 (`runs/s3contam.txt`, which now also lists qrexec calls from the qubes): one SSH login of mine inside
  s3B-4-patched, repeat 4 (see scenario 3), my launch login for level A 1.3 s before the first daemon was armed, and
  no other login or cron job inside any of the 16 runs. The 10 qubes' one-time update-check calls to dom0 came 307-308
  s after each qube's boot: 2 after the last scored window of s3A-1-stock and 8 during s3A-2-patched, 3 of them inside
  the scored window of its repeat 1 and 2 within 9 s before its repeat 2 (see scenario 3). No other qube made a qrexec
  call during the runs. Nobody else used the host: `qvm-ls --running` showed only dom0 before that session's qubes
  were created (`raw/151918-s3-00-precheck.txt`).

## Host restore

Receipts: `raw/132901-13-restore1.txt`, `raw/133025-14-restore2-receipt.txt`, `raw/133048-15-feature-error.txt`,
`raw/133119-16-freshness.txt`.

- The stock `qubes-qmemman` is active: pid 24824, `/usr/bin/python3 /usr/bin/qmemmand`, no `PYTHONPATH` in its
  environment.
- The installed `systemstate.py`, `qmemmand.py`, `/usr/bin/qmemmand`, `qmemman.conf` and the unit file have their
  original sha256. `rpm -V qubes-core-dom0` lists only `/var/run/qubes`, as before the test.
- All 12 throwaway qubes (c1-c3, i1-i7, the start-test PVH and HVM qubes) were shut down and removed (rc 0 each).
  There are no perf2bm LVs, units or timers, and the fail-safe timer was stopped.
- `/root/perf2bm-qm` (overlay, kit, runs) was removed after a sha256-checked copy reached AWS
  (`final/dom0-perf2bm-qm-final.tgz`, `71800d0c...`). At that point the overlay's three files still had the patched
  sha256 (`final/overlay-sha256.txt`).
- `qvm-ls` shows default-dvm, dom0 and fedora-44-xfce, the same list as before the test; only dom0 runs. dom0 has no
  features.
- One leftover: default-dvm now carries an empty `preload-dispvm` feature, written by qubesd during scenario 7.
  qubesd refuses to remove it through the Admin API ("permission denied for call admin.vm.feature.Remove+preload-dispvm";
  the feature is on the protected list in `qubes/ext/admin.py`). It is qubesd's own list of preloaded disposables and
  is empty, which is the normal state on a 4.3 system after preloading was turned off. It was not forced.
- Package freshness after the runs: `dnf5 ... --enablerepo=qubes-dom0-security-testing --refresh check-upgrade` in dom0
  returned rc 0 (nothing newer). qubes-core-dom0 4.3.53-1 is still the newest, and Xen 4.19.6-7 is installed. The
  template was updated with security-testing at 11:32-11:35 UTC and was not checked again.

After scenario 3, at 16:13-16:14 UTC (receipts `raw/161323-s3-11-restore1.txt`, `raw/161347-s3-12-restore2-receipt.txt`,
`raw/161350-s3-13-freshness.txt`):
- The stock `qubes-qmemman` is active again (pid 42174, `/usr/bin/python3 /usr/bin/qmemmand`, no `PYTHONPATH`). The
  five installed files have their original sha256, and `rpm -V qubes-core-dom0` lists only `/var/run/qubes`.
- The 10 scenario 3 qubes were shut down and removed (rc 0 each). There are no perf2bm units, timers or LVs.
  `/root/perf2bm-qm` was removed after a sha256-checked copy reached AWS (`final/dom0-perf2bm-qm-final-s3.tgz`,
  `ab6d4a1b...`); at that point the overlay's three files still had the patched sha256.
- `qvm-ls` shows default-dvm, dom0 and fedora-44-xfce; only dom0 runs. The empty `preload-dispvm` feature on
  default-dvm is still there (removing it failed again, "Got empty response from qubesd").
- `check-upgrade` with security-testing returned rc 0 (nothing newer): qubes-core-dom0 4.3.53-1, Xen 4.19.6-7, dom0
  kernel 6.18.64-1.

## What this shows and what it does not

It shows, on real Xen and real balloon drivers:
- The patched daemon applies surplus balances at most once per 5 s, plus urgent ones. Under the lab's churn that cut
  balances and target writes about 25 times and the qubes' balloon work about 9 times, with no swap-out or OOM kill.
  The patched count sat at its rate limit and stock was busy all the time, so the factor is set by how busy stock was
  on this host under this load. Quote the counts with the setup, not the factor.
- Under the same load the stock daemon falls behind its xenstore events. The patched daemon served a fast-growing qube
  and newly started qubes sooner, not later.
- All section-10 pass rules of the main run are met. The 6 s handout limit after a shutdown is the PR's own interval
  plus a margin, so meeting it only shows that the timer works.
- When memory was made short (scenario 3), both versions ran the low-memory path in every repeat, and with about 1 GiB
  missing they left the growing qube equally short. Four single repeats stood out, two with stock and two with the PR,
  none from the rate limit or the changed significance test. One of the PR's two followed the guests' update check.
  The other is an 18 s stall after a low-memory decision that stock's code makes the same way.

It does not show:
- Desktop responsiveness or any user-visible latency. Nothing like that was measured.
- CPU savings as a claim. qmemmand, balloon and Xen CPU time are reported only.
- Behaviour on laptops or desktops, with GPUs, with other memory sizes (memory was made short on a 32 GiB host, not on
  an 8 GiB machine), across suspend, over long runs, with PCI qubes, with a start that fails after memory was granted,
  with other templates or kernels, or on `main` (the tested files are 4.3.53 plus the PR's change).
- The model's exception for machines short of memory (an extra 0.6 s at most 15 MiB over 8 runs, with the other qubes
  changing their use). In scenario 3 the holders' own use did not change apart from one update check, the rate
  limit postponed nothing during a growth at levels B and C, and an effect of that size is below what that run
  resolves.
- The model's second exception: a `maxmem` raise on a running qube at the moment it starts to grow. On `main` such a
  raise is written to xenstore at once, and qmemman uses it from its next balance. It is covered by the separate
  scenario 3b report, [`s3b/RESULTS-3b.md`](s3b/RESULTS-3b.md), and its rerun with the rule,
  [`s3b-rerun/RESULTS.md`](s3b-rerun/RESULTS.md).
- The size of the effect on the workload of issue #11121. The churn is synthetic.
- Why the idle qubes i4-i7 keep reporting under the stock daemon, and how far behind stock falls at the default WARNING
  log level. The waits were measured at INFO and DEBUG. At WARNING only the qubes' balloon activity was seen, and it
  was the same.
- Cooperating hostile qubes. The model found no bound there, and this was not tested.

Limits of the design:
- The core A/B has 4 stock and 2 patched windows, so it gives a spread. Each main-run scenario ran once per arm; only
  its internal repeats (10 starts, 6 allocations, 3 shutdowns) give a spread. Scenario 3 ran 2 or 4 runs per arm and
  level, with 4 growths each; levels B and C ran stock first.
- The designer, operator and scorer are the same agent. The counts are mechanical, the lab's `analyze.py` was used
  unchanged, `analyze2.py` and `scenan.py` were written before the data they score (`scenan.py`'s error regex was
  widened in the review round, see `KIT-HISTORY.txt`), and all raw files are kept.
- These scripts were written after their data was seen and should be read as such: `errcount.py`, `lag.py`,
  `s2-delay.py` and `scen-checks.py`, and in the second review round `backlog.py` and `core-extra.py`, which follow
  that review's method (fixes and changes in `KIT-HISTORY.txt`).
- For scenario 3, level C (its growth script and its spare-memory target) was added after levels A and B had been
  seen. `s3an.py` was written before the runs and checked on the scenario 2 runs. Its peak-allocation and
  pause fields, the pooling in `s3sum.py`, and `s3cases.py`, `s3contam.py`, `s3detail.py`, `s3trace.py` and
  `s3replay.py` were written after the data was seen. So were the review round's `s3review.py` and the extension of
  `s3contam.py` to qrexec calls. The replay written for that review (`fs3lib.py`, `fs3_replay.py`) is kept unchanged;
  re-run on this run's files, its output is byte for byte the reviewer's.

## Files

| path | contents |
|---|---|
| `RESULTS.md`, `HANDOFF.md` | this report, and the hand-off |
| `raw/` | every dom0 step: the script sent (`.sh`) and its full output (`.txt`), named by UTC time |
| `runs/s1w*-*`, `runs/s2w*-*` | the six core windows: `driver.log`, `rec.txt`, `journal-unit.txt`, `journal-all.txt`, snapshots, `summary.json`, `summary2.json` |
| `runs/guest-core`, `runs/guest-phaseB` | the guest sampler logs of all 10 qubes, with clock offsets |
| `runs/s9-*`, `s5-*`, `s7-*`, `s2-*`, `s1-*`, `s8-*`, `s8b-*`, `s4-*` | scenario runs: `scen.log` with time marks, recorder, journals, `scen-summary.json` |
| `runs/s3A-*`, `s3A2-*`, `s3B-*`, `s3C-*`, `runs/guest-s3` | the 16 scenario 3 runs (`scen.log`, `rec.txt` with 0.1 s samples, journals, `s3-summary.json`) and that session's guest sampler logs |
| `runs/s3an-all.txt`, `s3sum.txt`, `s3cases.txt`, `s3contam.txt`, `s3detail.txt`, `s3replay.txt`, `s3trace-*.txt`, `s3review.txt`, `fs3_replay.out`, `fs3_replay.jsonl`, `phaseS3-*.log`, `FETCH-LOG-s3.txt` | scenario 3: scores per repeat, spreads per arm, the case checks, the review round's checks and replay, runner logs, fetch log |
| `runs/core-table.md`, `core-aggregate.json`, `core-errcount.txt`, `core-extra.txt`, `backlog.txt`, `lag-debug-runs.txt`, `s2-delay.txt`, `scen-checks.txt` | derived tables |
| `runs/series-*.log`, `runs/phase*.log` | runner logs |
| `runs/*.tgz`, `runs/FETCH-LOG.txt` | the tarballs as fetched from dom0, and their sha256 on both ends |
| `kit/` | the nested-lab kit, unchanged |
| `kit2/` | the scripts used here, with `SHA256SUMS` and `KIT-HISTORY.txt` |
| `overlay-build/` | dom0's installed `qubes` package as copied out, the patched files, `patch-apply.log` |
| `final/` | the last copies of the dom0 test directory before it was deleted (`dom0-perf2bm-qm-final.tgz`, and `dom0-perf2bm-qm-final-s3.tgz` after scenario 3) |
| `scripts/` | the AWS-side helper scripts |

