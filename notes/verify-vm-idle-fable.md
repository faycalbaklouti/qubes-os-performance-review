# Adversarial verification of `notes/vm-idle.md` (reviewer: anthropic/claude-fable-5-2, tag `fable`)

Date: 2026-12-08. Scope: all 10 findings, the 4 patches `patches/vm-idle-*.patch`, the sim harness and the
qrexec test results under `bench/vm-idle/`. My working files: `verify-fable/vm-idle/` (tests, traces, build
scripts). Nothing in `src/`, `bench/` or `patches/` was modified. No lab qube was created or touched (one
read-only `xenstore-read` loop in lab dom0). One modest allocation test ran in my own real-hardware qube.

Evidence tiers used below:
- **RH** = read-only observation of `disp4869` (real Qubes 4.3 hardware, qubes-utils 4.3.19, qrexec 4.3.15),
  plus three 300-400 MB allocation bursts in that qube (freed after 4 s; no swap or OOM occurred).
- **RH-trace model** = a 120 s `/proc/meminfo` + `current_kb` trace of that qube (20 ms resolution) replayed
  through the unmodified and the patched `meminfo-writer.c` in the author's virtual-time harness. Open loop:
  qmemman's reaction to different reports is not modelled.
- **Harness** = upstream socket-vchan test fixture on the AWS host, clang ASan/UBSan.
- **Sim** = the author's `sim.c`, re-run by me. **Source** = code reading at the commits in `upstream-commits.txt`.

## Verdict table

| # | Finding | Verdict | One-line reason |
|---|---|---|---|
| 1 | meminfo-writer polls every 100 ms; back-off patch (R4.3 + main 0002) | **CONFIRMED-WITH-CORRECTIONS** (waste: confirmed; savings and risk statements: corrected; patch not ready to ship as is) | Waste is real and re-measured. The patch keeps the protocol. But the 100 ms sample is the dominant part of today's burst response on real hardware, savings on the only real machine observed are about half the claimed ones, and no burst was ever tested live with the patch. |
| 2 | main/v4.4.0: `memory/swapinfo` rewritten every tick | **CONFIRMED** | Bug, scope and 2-line fix are correct; tests fail before / pass after (re-run). |
| 3 | Redundant update checks; check fires at unpause | **CONFIRMED-WITH-CORRECTIONS** | Code claims correct. Fix option (a) as worded ("checked in the last 24 h") would let one compromised AppVM suppress update checks for its template: reject that half. |
| 4 | Debian printer applet runs with cups off; hide code is dead | **CONFIRMED-WITH-CORRECTIONS** | Dead branch confirmed. Drop-in is safe for printing. "23 MB" is an accounting figure (18 MB anon x 1.3). Not re-checked live. |
| 5 | qrexec-agent wakes every second; patch | **CONFIRMED-WITH-CORRECTIONS** | No hang or lost-wakeup path found; tests reproduced. But the patch leaks a blocked SIGTERM into every `logger` child (demonstrated). One-line fix needed. |
| 6 | `Persistent=true` timers re-run at each AppVM boot | **CONFIRMED-WITH-CORRECTIONS** | Remove `unbound-anchor` from the list: templates have no network, so "templates keep refreshing the DNSSEC anchor" is wrong. |
| 7 | GUI agent 1 s liveness poll | **CONFIRMED** (as a proposal with a stated trade-off) | Code as described. |
| 8 | icon-sender memory | **CONFIRMED** (numbers) / cause **UNVERIFIABLE** | RH re-measured: 7.4 MB anon + 23.3 MB swap = 30.6 MB. Leak cause remains a guess, as the report says. |
| 9 | abrt in every Fedora qube | **CONFIRMED** (source + RH process list) | Owner decision, as stated. |
| 10 | Debian small items | **CONFIRMED** at source level; wpa_supplicant D-Bus activation still **unverified** | As stated in the report. |

---

## 1. meminfo-writer back-off

### What I confirmed
- **Waste (RH, re-measured now):** `/proc/541/schedstat` = `368884916487 152923589956 7385794`, process age
  711,816 s. That is 49.95 us CPU per wakeup, 10.38 wakeups/s, 0.052 % of one CPU. Matches the report.
- **Patches are what the report says.** `patch -p1` of each patch onto the upstream file gives exactly the
  files in `bench/vm-idle/variants/` (`diff` empty for main+0001, main+0001+0002, v4.3.19+R4.3 patch).
  `release4.3` branch head (252cbdb = v4.3.20) has the same `meminfo-writer.c` as v4.3.19.
- **Sim re-run:** output identical to `bench/vm-idle/sim-results.txt` (`diff` empty; 9 failed assertions, all
  in unpatched variants, 0 in patched ones). All variants compile with gcc and clang
  `-Wall -Wextra -Werror -fsanitize=address,undefined`.
- **Protocol unchanged.** The diff touches only: three assignments in `parse()`, the return value of
  `update()`, the new `next_delay()`, and the `usleep()` argument. Keys (`memory/meminfo`, `memory/swapinfo`),
  decimal value format, the 30 MB / 15 MB thresholds, argv, pidfile creation and the SIGUSR1 wait
  (`:242-279` in the patched main file) are byte-for-byte the same code. `usleep(1000000)` returns 0 on glibc
  (checked). The first report after start is still sent (`prev_used_mem == 0`).
- **The 76.9 % rule is consistent with qmemman.** `algo.py:26,54-60`: pref = 1.3 x used. A qube that only gets
  its pref has used/total = 1/1.3 = 76.9 % = the writer's existing `used/10 > (total+12)/13` test. In fact
  `balance_when_enough_mem()` multiplies by 0.999 (`algo.py:130`) and `mem_set()` writes target - 16 MiB
  (`systemstate.py:196-200`), so a qube held exactly at pref is slightly **above** the line and keeps 100 ms.
  Under host memory shortage (`balance_when_low_on_mem`, `algo.py:179-214`) acceptors are below pref, so they
  also keep 100 ms. Swap counted as used pushes a qube towards the 100 ms side and shrinks the computed
  headroom. All of that errs on the safe side.
- **Security.** Qube-side only (and dom0's own writer reading dom0's own `/proc`). dom0 parsing
  (`algo.py:37-44`) is untouched, same keys and format, fewer and coarser reports. A qube can already write
  any value at any time, so no new channel and no finer timing signal. Agreed.

### Corrections

**C1. On real hardware the writer's sampling is the dominant part of today's burst response. The report
treats the added delay as minor.** RH measurement with the unmodified writer (files `trace/rh-burst-*.txt`):

| Burst in my qube | First report > +30 MB | dom0 raised the target | Balloon +20 MB | Balloon at new size |
|---|---|---|---|---|
| 300 MB at 600 MB/s | +209 ms | 9 ms after the report | +271 ms | about +390 to +470 ms |
| 400 MB at 1000 MB/s | +100 ms | 11 ms after the report | +136 ms | +274 ms |
| 300 MB at 300 MB/s (already at maxmem) | +230 ms | n/a | n/a | n/a |

Verbatim from run 1: `EV 4.211 meminfo 6136176` then `EV 4.220 target 8054036` (burst started at 4.002).
So qmemman reacts within about 10 ms and the balloon delivers within a further 30-250 ms. The 100-230 ms
detection is half or more of the whole response. With the patch, a qube that has been stable gets its next
sample up to min(1 s, headroom / 1 GiB/s) later, so the worst-case response goes from roughly 0.15-0.45 s to
roughly 1.05-1.4 s. This is a model statement: nobody has run a burst against the patched writer on a
memory-constrained host.

**C2. 1 GiB/s is a design choice, not an upper bound on real allocation speed.** RH: one Python thread
touching fresh anonymous memory reached **2.88 GiB/s** (`600 MB in 0.203 s`) in this 4-vCPU qube. A single
thread can therefore use up 1 GiB of headroom in about 0.35 s while the patched writer may sleep 1 s.

**C3. The bound leaves no time for the reaction.** `next_delay()` guarantees only that a sample is taken
before a 1 GiB/s burst has used all of (total - used). Memory arrives 40-250 ms after the report (C1). The
burst rate a qube can absorb without reclaiming is therefore about headroom / (interval + 0.15..0.4 s):

| Headroom | Today (100 ms) | Patched |
|---|---|---|
| 300 MB | about 750 MB/s | about 500 MB/s (interval 293 ms) |
| 1 GiB | about 2.5 GiB/s | about 0.8 GiB/s (interval 1 s) |

**C4. "Headroom" overstates what can be reclaimed.** `sample_mem_total - sample_used_mem` equals
MemFree + Buffers + Cached - SwapUsed. `Cached` includes shmem/tmpfs (browser shared memory, `/tmp`,
`/dev/shm`), dirty and mapped pages. `MemAvailable` is already inside the bytes the writer reads (line 3 of
`/proc/meminfo`) and would be the more honest input. (In my qube the formula happens to be conservative,
1.94 GiB versus MemAvailable 2.47 GiB, only because 0.67 GiB of swap is in use.)

**C5. Can it cause swapping, OOM or failed allocations?**
- Page-cache eviction and brief swapping: **yes, more likely than today** in one specific case: a qube that
  was stable for a few seconds, is below 76.9 %, and then allocates faster than about headroom / 1.3 s.
  Heavy page load in an idle browser qube, a compile starting, or a JVM/model load fit that pattern.
- OOM kill: I see no realistic path. The qube would have to use all free memory, all cache and its swap
  before the delayed report plus about 0.3 s; reclaim throttles the allocator first, and systemd-oomd needs
  sustained pressure. Not demonstrated either way.
- Failed `mmap`/`malloc`: unchanged. The heuristic overcommit check does not depend on report timing.
- Preloaded disposables: dom0 sets them to pref before pausing (`dispvm.py:741-766`), so they sit on the
  76.9 % line and keep 100 ms. No added delay there, and no saving.

**C6. Savings are overstated for real machines.** The lab number (4.97 -> 0.97 wakeups/s) is the best case:
the lab host has 6.2 GiB of free Xen memory and every lab qube sits at maxmem with used/target of 9-36 %
(dom0 `xenstore-read` loop, 6 domains). On the user's real machine my qube sits at 71-79 % of its allocation
and its balloon target changes about once a second.
- RH-trace model, 120 s (`trace/rh-trace-1-replay.txt`):

  | Writer | Samples/s | meminfo reports | dom0 view stale by > 30 MB | > 100 MB | Max staleness |
  |---|---|---|---|---|---|
  | v4.3.19 | 10.01 | 86 | 4.83 s | 0.20 s | 169 MB |
  | patched | 4.85 | 77 | 10.15 s | 0.71 s | 195 MB |

  So about **-52 % samples**, not -90 %, and dom0's view is stale twice as long. The patched writer spent
  only 6 s of 120 s at an interval above 800 ms.
- Any balloon size change resets the back-off (`sample_mem_total == last_total`). Synthetic idle qube
  (600 MB used of 1500 MB, usage constant) whose target changes every 0.6 / 1.2 / 2 / 5 / 15 s: patched rate
  4.59 / 3.03 / 2.29 / 1.60 / 1.30 samples/s. The dom0-mgmt notes measured 0.8-1.8 target writes/s reaching
  this qube, so an idle qube on this machine would save about 55-70 %, not 90 %.
- On a host with no spare memory, qubes sit at pref and stay at 10/s (see the 76.9 % analysis above): no
  saving at all. "About 115 fewer wakeups/s for 12 qubes + dom0" is an upper bound for hosts with spare RAM.
- The whole CPU benefit is 0.05 % of one CPU per qube (RH). Power was not measured.

**C7. qmemman churn (asked by the coordinator).** In the RH-trace model the patch sends 77 instead of 86
reports (-10 %) and the sum of |change reported| goes from 3994 MB to 3874 MB (-3 %). That is not a churn
fix; the reduction comes from the same coarser sampling that delays detection. Churn caused by other qubes
in turn limits the back-off (C6).

**C8. Test coverage is thinner than "prototype + tests" suggests.**
- The only burst scenarios are 600 MB/s for 1 s, with +-0.4 MB of noise, in `argc == 3` mode. Nothing above
  the 1 GiB/s design rate, nothing with realistic jitter, nothing that runs out of headroom.
- The burst assertion is "reported within 1.1 s", which is the patch's own bound. It cannot fail for the
  behaviour under review.
- The live lab A/B measured idle wakeups only. The lab cannot show the burst behaviour at all, because every
  lab qube is already at maxmem.
- The pidfile/SIGUSR1 path is not exercised by any test (the code is unchanged, so this is low risk).

**C9. Packaging.** The patch paths are `a/meminfo-writer.c`, not `a/qmemman/meminfo-writer.c`:
`git apply --check` fails at the repo root and passes with `--directory=qmemman`. Patch 0002 for main depends
on 0001 (without it every tick counts as "reported" and the back-off never engages). There is no switch:
dom0's own writer gets the back-off too. dom0 pref has a 350 MB boost, so dom0 is usually below the line and
would back off; dom0 memory pressure costs more than a qube's.

### What I would require before this goes anywhere
1. A real-hardware A/B on a host where qubes are not at maxmem: stop the service in one test qube, run each
   binary, leave it stable for 30 s, then allocate at 0.3, 1 and 3 GiB/s. Expected observable: time from burst
   start to the first `memory/meminfo` change and to `current_kb` rising, plus `pswpout` / `pgsteal` deltas
   from `/proc/vmstat`. `verify-fable/vm-idle/trace/rhburst.py MB RATE out.txt` records exactly this.
2. A smaller cap. `IDLE_DELAY_FACTOR 3` or `4` (300-400 ms) keeps 67-75 % of the saving and limits the added
   delay to 0.2-0.3 s. Use `MemAvailable` for the burst bound, and make the factor tunable so dom0 can stay
   at 100 ms at first.
3. Do not propose it for release4.3 until (1) is done. Finding #2 does not depend on it.

## 2. swapinfo every tick (main / v4.4.0)

**CONFIRMED.**
- Code: `meminfo-writer.c:15` zero-initialised `prev_used_swap`, `:100` `|| prev_used_swap == 0`. With no swap
  in use the clause is true on every sample. dbf2372 ("Assign previously used swap", for #11164, commit
  message "Avoids reporting too frequently") only helps when swap is in use.
- The `-1` sentinel is correct: `long prev_used_swap = -1`, test `prev_used_swap < 0`, assignment happens
  inside `if (used_swap >= 0)`, so after the first report the value is >= 0 and the sentinel cannot recur.
  `used_swap - (-1)` cannot overflow. The first report is still sent (sim: `swapinfo_writes=1` at idle;
  0 -> 50 MB -> 0 gives exactly 3 writes).
- Re-run: `idle: swapinfo reports <= 1` fails on upstream main (got 1200) and passes with the patch (got 1);
  `swap: 3 swapinfo reports` fails (801) and passes (3).
- Scope: `release4.3` head (v4.3.20) has no swapinfo code; RH binary 4.3.19 not affected. v4.4.0 is one
  packaging commit behind main and has the bug.
- Consumer: only `qubes/app.py:681-687` (stats, read on demand, no watch). Nothing relies on periodic
  rewrites. A qube that already has swap in use is not affected by the bug (my RH trace, 652 MB swap used,
  gives 1 swapinfo write on unpatched main).
- Upstream: no open PR in qubes-linux-utils touches this (8 open PRs checked); #11164 is closed as
  not planned and mentioned the missing assignment, which dbf2372 addressed only partly.
- Corrections: same path prefix issue as C9. The live lab row "0 writes with the fix" is a 30 s window after
  start, so the first write is outside it; the sim covers the first write.
- Security: qube-side, fewer writes of the same value, dom0 unchanged. No concern.

## 3. Update checks

**CONFIRMED-WITH-CORRECTIONS.**
- Code confirmed: timer `OnBootSec=5min`/`OnUnitActiveSec=2d`; `upgrades-status-notify` sends 0 or 1;
  `qubes/api/misc.py:157-170` ignores an AppVM's answer when the template runs, when it is 0, or when the
  qube is outdated. RH: `/qubes-vm-type` = `AppVM` in a disposable and `qubes-update-check` is in
  `/run/qubes-service`. RH clocksource is `tsc`, consistent with the timer coming due across a pause.
- **Security correction for fix option (a).** A dom0 hint of the form "checked in the last 24 h" must not be
  derived from qube reports. Today a compromised AppVM cannot suppress anything: its "0" is ignored and the
  other qubes of the template still check. If "some qube reported in the last 24 h" made the others skip, one
  compromised AppVM could report 0 every day and keep its template from ever being flagged until the template
  itself runs. That reduces the availability of update notifications, which the brief protects. The safe half
  is "template is already flagged `updates-available`": then further checks add nothing. That half saves less,
  because most of the time there are no updates.
- Options (b) and (c) are timing changes inside the qube and are fine.
- Evidence tier stays as the report says: the unpause test used `qvm-pause` on a normal AppVM, not a
  preloaded disposable. I did not re-check the RH journal numbers.

## 4. Debian printer applet

**CONFIRMED-WITH-CORRECTIONS.**
- Dead branch confirmed: `init/control-printer-icon.sh` is referenced only by
  `vm-systemd/cups.service.d/30_qubes.conf:6` (`ExecStartPost`, behind
  `ConditionPathExists=/var/run/qubes-service/cups`) and by the SysV script. With cups off, the unit is
  skipped and the hide branch cannot run. Extra detail: the two `sed` lines are not inverses (hide inserts
  `QUBES;` at the front, show removes `;QUBES`), so even where it ran it could not undo itself.
- `cups` is not in `DEFAULT_ENABLED_APPVM` on main (`qubes-sysinit.sh:11`) nor on RH 4.3.48, so "cups off" is
  the default for AppVMs and disposables.
- Does the drop-in break something users rely on? Printing does not depend on the applet. With the `cups`
  qvm-service off, cupsd cannot start at all (the condition is on `cups.service`, which also blocks socket
  activation), so the applet has nothing to talk to. Enabling the service takes effect at the next qube
  start, when `/run/qubes-service/cups` exists and the wrapper starts the applet. One edge case: a user who
  prints to a remote CUPS server through `/etc/cups/client.conf` without the local service loses the job
  notification icon until the `cups` service is enabled.
- "~23 MB host RAM per qube" is 18.1 MB anon x 1.3 (qmemman accounting). The measured figure is 18 MB anon /
  27 MB PSS, from one lab qube. I did not re-run a Debian qube, and I did not check the Debian `Exec=` line;
  the drop-in replaces it anyway. Fedora 44 on RH does not have the package installed.

## 5. qrexec-agent 1 s wakeup

**CONFIRMED-WITH-CORRECTIONS.** RH re-measured: `/proc/681/schedstat` gives 736,062 wakeups in 711,815 s =
1.03/s.

### Hang / lost-wakeup review (source, patched file)
- Signals: SIGCHLD and now SIGTERM are blocked except inside `ppoll()` (`:1087-1093`, empty mask passed at
  `:1125`). A signal arriving between the loop checks (`:1099`, `:1105`) and `ppoll` stays pending and makes
  `ppoll` return EINTR at once. No lost wakeup. Blocking SIGTERM was necessary: with the old code a SIGTERM
  in that window was only noticed at the next 1 s tick.
- Child exit, including the wait-for-session child (`:808-836`): SIGCHLD -> EINTR -> `reap_children()`.
- Trigger clients: timeout is recomputed every iteration from the oldest `accepted_at`; a client accepted
  after `ppoll` is covered by the next iteration. If the computed time left is 0 while `expire_trigger_clients()`
  has not fired yet, the loop spins once and then expires it.
- vchan data: `ppoll_vchan()` calls `libvchan_data_ready()` first, which sets the notify bit before reading
  the ring (Xen `tools/libs/vchan/io.c:96-101,148-155`), so a write that races with the check produces an event.
- vchan full (`nfds == 1`, now with no timeout): `libvchan_buffer_space()` at `:1111` requests a
  notification (`io.c:190-197`), and the reader sends it (`io.c:103-112,304`). Sound by reading; **not
  exercised by any test and not run on Xen.**
- Nothing in the loop depended on the tick for liveness: the main loop never calls `libvchan_is_open()`.

### Tests (Harness, my build; `verify-fable/vm-idle/qrx-*.txt`, `test_verify_fable.py`)
| Check | Upstream | Patched |
|---|---|---|
| Context switches in 6 s idle | 6 | 0 |
| `agent.py` suite | 73 passed, 5 failed | 73 passed, 5 failed (same 5) |
| Incomplete trigger closed after | 5.005 s | 5.005 s |
| Two staggered incomplete triggers | 5.504 s and 5.006 s | 5.002 s and 5.003 s |
| SIGTERM at a random moment, 25 runs, max exit time | 3.3 ms | 3.5 ms |
| SIGTERM with a pending trigger client | 3.2 ms | 1.1 ms |
| `MSG_CONNECTION_TERMINATED` after child exit | 0.6 ms | 0.7 ms |

### Defect found: blocked SIGTERM leaks into `logger`
The report says children reset their signal mask before exec (`:169-170`, `:570-571`). That is true for
`do_exec()` and the wait-for-session child, but not for `open_logger()` (`libqrexec/open_logger.c:25-29`),
which forks and `execvp("logger", ...)` from the data-handling child (`qrexec-agent-data.c:176,308`) without
touching the mask. The blocked set survives exec. Demonstrated while a service was running:

```
upstream: RESULT child logger   SigBlk=0x10000  TERM_blocked=False CHLD_blocked=True
patched : RESULT child logger   SigBlk=0x14000  TERM_blocked=True  CHLD_blocked=True
patched + mask reset in open_logger(): SigBlk=0x0
```

So with the patch every per-call `logger` process ignores SIGTERM until its stdin closes. Impact is small
(logger exits on EOF; the unit uses `KillMode=process`), and no security impact is demonstrated, but it is an
unintended behaviour change and the report's statement is wrong. Fix: reset the mask in the `open_logger()`
child (`verify-fable/vm-idle/suggested-open_logger-sigmask-reset.diff`, verified above), or reset it once in
the child of `handle_new_process()`.

### Other corrections
- Evidence tier: the 6 -> 0 result is from the socket-vchan fixture. No patched agent ran in a Xen qube.
- The patch path is `a/qrexec-agent.c` (needs `--directory=agent`), and the new idle test is not part of it.
- Security: qube-side, dom0 daemon and policy untouched; the 5 s trigger timeout is still enforced (and is
  now more precise). No concern beyond the mask leak.
- Upstream: no open PR for this among the open qrexec PRs.

## 6. Persistent timers

**CONFIRMED-WITH-CORRECTIONS.** #10599 exists (open, affects-4.3). RH has `unbound-anchor.timer`
(`OnCalendar=daily`, `Persistent=true`), `raid-check`, `logrotate`, `fstrim`.
- **Correction:** the security argument "templates keep refreshing the DNSSEC anchor, which AppVMs inherit"
  does not hold. Qubes templates have no network by default (only the updates proxy), and `unbound-anchor`
  fetches directly. Network-connected AppVMs are today the only place where the timer can succeed. Drop
  `unbound-anchor.service` from the proposed list, or state plainly that the anchor would then change only
  through package updates. No security impact demonstrated either way.
- The other units (raid-check, e2scrub_all, dpkg-db-backup, man-db) are fine to condition on
  `/run/qubes/persistent-full`. Per-run cost is still unquantified, as the report says.

## 7-10
- **7 (GUI agent):** `gui-agent/txrx-vchan.c:88` `poll(fds, nfds, 1000)` then `libvchan_is_open()`. As
  described. A longer timeout delays reconnection after a GUI daemon that dies without closing the vchan.
  Owner decision; nothing to correct.
- **8 (icon-sender):** RH now: Anonymous 7,356 kB + Swap 23,268 kB = 30.6 MB. The growth cause is unverified
  and the report says so.
- **9 (abrt):** RH runs abrtd and three abrt-dump-journal processes; the Qubes drop-in only excludes
  minimal-netvm/usbvm. Confirmed as a proposal.
- **10 (Debian items):** preset lines confirmed (`75-qubes-vm.preset:58,59,110`). The wpa_supplicant change
  also applies to a Debian-based sys-net and depends on D-Bus activation, which nobody tested. Keep it marked
  unverified.

## Not done
- No run of any patched binary on real hardware or in a Xen qube.
- No Gemini review is implied by this file.
- Lab: read-only only. A live burst A/B is not possible there while all qubes sit at maxmem.
