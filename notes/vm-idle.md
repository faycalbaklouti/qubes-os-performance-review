# vm-idle: what every running qube (and dom0) pays while doing nothing

Reviewer area: `vm-idle`, 2026-12-08. Source: upstream default branches listed in
`notes/upstream-commits.txt` (qubes-linux-utils caf6beb0f4a5, qubes-core-qrexec af105736920a,
qubes-core-agent-linux 573c5c057134, qubes-gui-agent-linux 2ff799ab8542, qubes-core-qubesdb ec67cc96a39d,
qubes-core-admin 73933dd1f5c4, qubes-linux-kernel 44b9a3c532aa, qubes-builder-rpm 0839bbf74a8a,
qubes-builder-debian 4560d9d14806), plus release tags v4.3.19 / v4.3.20 / v4.4.0 of qubes-linux-utils and
v4.3.15 of qubes-core-qrexec where stated.

Evidence sources, kept separate throughout:
- **Real hardware (RH)**: read-only `/proc` and journal observations of `disp4869`, a Fedora 44 disposable on the
  user's real Qubes OS 4.3 machine (qubes-utils 4.3.19, kernel 7.3.4), up for 8.1 days. Also one tiny read-only
  microbenchmark (reads `/proc/meminfo` and sysfs only).
- **Lab**: nested Qubes 4.3.2 on AWS. I used throwaway qubes `pb-idle-1` (fedora-44-xfce) and `pb-idle-2`
  (debian-13-xfce), later `pb-idle-3` (fedora-44-xfce), with memory 400 / maxmem 1500, no netvm, and kernelopts reset
  to the upstream default `swiotlb=2048` to avoid the lab's journald-debug and mem_profiling kernel options. All three
  are removed. From about 00:30 to 02:00 the lab was saturated by other sessions: every domain showed 70–100 % CPU in
  xentop, and pb-idle-1's console logged `hrtimer: interrupt took 28132468 ns`. **Lab timings from that window are
  invalid**; only counts are used. The live tests for findings #2 and #3 ran at 02:05–02:20, after the lab had
  recovered (domains at 4–11 % CPU).
- **Sim**: a deterministic virtual-time harness that compiles the **unmodified** upstream `meminfo-writer.c` and
  redirects only its I/O, clock, fork and xenstore calls (`bench/vm-idle/sim/`).
- **Source**: reading the code at the commits above.

Raw evidence: `bench/vm-idle/evidence-realhw-and-lab.txt`. Patches: `patches/vm-idle-*.patch`.
Reproduction: `bench/vm-idle/README.md`.

## Ranked findings

| # | What wastes resources | Who pays | Evidence (tier) | Size | Fix | State |
|---|---|---|---|---|---|---|
| 1 | `meminfo-writer` reads `/proc/meminfo` every 100 ms, forever | every qube with memory balancing, and dom0 | RH: 10.37 wakeups/s, 50 µs CPU per wakeup; RH microbench: the work itself is 3.5–3.8 µs; Lab A/B: 4.97 → 0.97 wakeups/s; Sim: 10.00 → 1.00–1.50 samples/s with the same reports | ~9 wakeups/s saved per idle qube with spare memory; ~115/s for 12 qubes + dom0 | back off while usage is stable (patch for R4.3 and main) | prototype + tests |
| 2 | **main / R4.4-devel only:** `memory/swapinfo` is rewritten on every 100 ms tick while no swap is in use | every qube and dom0, once main ships | **Live lab:** 291 writes in 30 s (9.7/s) from one idle qube; dom0 xenstored context switches 12.4/s vs 0.7/s baseline; 0 with the fix. Sim on unmodified main: 1200 writes in 120 s; Source | 10 xenstore writes/s per qube → ~130/s into dom0's xenstored for 12 qubes + dom0 | 2-line fix | prototype + tests |
| 3 | Update check: every AppVM and disposable re-downloads its template's package metadata. Results are mostly discarded by dom0, and an overdue check fires the moment a paused qube (e.g. a preloaded disposable) is unpaused | every AppVM/disposable that lives > 5 min, then every 2 days of uptime | RH journal: 0.85–4.4 s CPU, 259–489 MB memory peak per check, ~10 MB metadata (Fedora updates repo); Source (dom0 handler); **Live lab:** check started 0.26 s after `qvm-unpause` of a qube paused across its 5-min mark | per check, × number of qubes per template | dom0 hint to skip redundant checks; delay after unpause | proposal |
| 4 | Debian: the printer tray applet (Python) starts in every GUI qube even with cups off. The Qubes code meant to hide it can never run | every Debian xfce qube | Lab: 18.1 MB anon, 27 MB PSS; Source: dead branch | ~23 MB host RAM per qube (qmemman gives 1.3× used) | one autostart drop-in (existing blueman pattern) | proposal (trivial) |
| 5 | `qrexec-agent` wakes every second with nothing to do | every qube | RH: 1.03 wakeups/s; Lab: 1.0/s; Test: upstream 6 → patched 0 context switches in 6 s idle; upstream agent suite identical before/after | 1 wakeup/s per qube | timeout only when a trigger client is pending (patch) | prototype + tests |
| 6 | Distro timers marked `Persistent=true` re-run at every AppVM boot, because their stamp comes from the (rarely started) template | every AppVM/disposable boot | Lab: `list-timers` right after boot on both templates; RH journal | seconds of CPU/IO per boot; results land on the non-persistent root | skip a few in non-persistent qubes | proposal |
| 7 | GUI agent wakes every second to check whether the GUI daemon died | every GUI qube | Lab: 1.0/s; Source | 1 wakeup/s per GUI qube | longer timeout (slower reconnect after a GUI daemon crash) | proposal, GUI owner decision |
| 8 | `icon-sender` (Python) holds 16 MB anon at start, 30.6 MB after 8 days | every GUI qube | Lab + RH; cause of growth **unverified** | 16–30 MB anon per GUI qube | handle DestroyNotify, unchecked request; long term: C | proposal |
| 9 | Fedora: abrt (4 daemons) in every qube, while its crash data lands on the non-persistent root | Fedora qubes | Lab + RH | ~8.5 MB anon per qube, ~0 wakeups | run only in templates/standalones | proposal, owner decision |
| 10 | Debian small items: `haveged`, `wpa_supplicant` enabled in AppVMs, `xiccd` | Debian qubes | Lab | 0.5 wakeups/s + ~7 MB | presets | proposal |

Typical-desktop arithmetic below assumes 12 running qubes plus dom0. All CPU numbers are guest CPU only and exclude
Xen's own cost per vCPU wakeup, which I did not measure. No power measurement was done.

---

## 1. meminfo-writer polls every 100 ms (R4.3 and main)

**What the code does.** `qubes-linux-utils qmemman/meminfo-writer.c:258-261` (main; R4.3 v4.3.19: `:229-232`) runs
`for (;;) { update(); usleep(delay); }`. The delay is 100 000 µs, set by `qmemman/qubes-meminfo-writer.service:8`
(`meminfo-writer 30000 100000 /run/meminfo-writer.pid`) and `qubes-meminfo-writer-dom0.service:9`. Each tick
(`update()`, `:148-174`) does three `pread()`s (balloon `current_kb`, `/proc/meminfo`, which the kernel regenerates
in full each time, then `current_kb` again), `sscanf()`-parses the first 16 lines and does a malloc/free. It writes
xenstore only when used memory moved by more than 30 MB. When the qube uses more than 10/13 of its allocation, a
rise of more than 15 MB is enough (`:82-94`).

**Who consumes it and what they rely on.** `qmemmand` watches `/local/domain/<id>/memory/meminfo`
(`qubes-core-admin qubes/tools/qmemmand.py:60-61,122-125`). Each write calls `refresh_meminfo()` → `do_balance()`
(`qubes/qmemman/systemstate.py:387-397`, `:491`), which re-reads all domains and redistributes memory. qmemman
gives each qube `pref = 1.3 × used` (`qubes/qmemman/algo.py:26,54-60`) and shares spare host memory on top
(`algo.py:109-174`). So a qube normally has free+cache headroom of at least 30 % of its used memory, more when the
host has spare RAM. The 100 ms interval matters only when usage **rises quickly**: the report must arrive before the
qube eats through that headroom.

**Why it is wasteful.** When nothing changes, the writer still wakes 10 times a second in every qube and in dom0.
On real hardware the long-running service has used 364.41 s of CPU over 7,292,662 wakeups, i.e. **49.97 µs per
wakeup**, 10.37 wakeups/s and 0.052 % of a CPU (RH, `/proc/541/schedstat`). The same work in a warm loop costs only
**3.5–3.8 µs** (RH microbenchmark: pread 1.6 µs, parse 1.3–1.5 µs). About 93 % of the cost is the wakeup itself: the
vCPU leaves idle, Xen schedules it in, and it runs with cold caches. Faster parsing would therefore not help; only
fewer wakeups do. In the lab it is the top CPU user of every idle qube I profiled (9.8–9.9 wakeups/s). In the shared baseline it is
the top CPU user of idle sys-firewall, and second in sys-whonix after journald, which the lab's kernelopts inflate.

**Fix (prototyped, patches below).** Sample adaptively:
- Start at 100 ms. After each *stable* sample, double the interval, up to 10 × delay (1 s with the default
  arguments).
- A sample is stable when: nothing was reported; used memory and used swap moved by at most threshold/8 (3.75 MB)
  since the previous sample; the balloon size is unchanged; and the qube is not in the existing "nearly full" range
  (the same `used/10 > (total+12)/13` test the writer already uses for urgent reports).
- The interval is also never longer than the time a **1 GiB/s** allocation burst would need to use up the qube's free
  part of its allocation. So a qube with 300 MB headroom is sampled at least every ~290 ms.
- Any change returns to 100 ms immediately.
- xenstore keys, value format, thresholds and the command line are unchanged.

Patches:
- `patches/vm-idle-qubes-linux-utils-release4.3-meminfo-writer-backoff.patch` (against v4.3.19).
- `patches/vm-idle-qubes-linux-utils-main-0002-meminfo-writer-backoff.patch` (against main, on top of fix #2).
- Both build with `-Wall -Wextra -Werror` and under ASan/UBSan.

**Deterministic test (Sim, `bench/vm-idle/sim-results.txt`).** Each run covers 120 s of virtual time. The idle
assertion "≤ 2 samples/s" fails before the fix and passes after; all behaviour assertions pass for every variant.

| Scenario | upstream v4.3.19 / main | patched |
|---|---|---|
| idle, 700 MB headroom | 10.00 samples/s, 1 report | 1.50 samples/s, 1 report |
| idle, 1.2 GB headroom | 10.00 samples/s | 1.00 samples/s |
| nearly full (79 % of allocation) | 10.00 samples/s | 10.00 samples/s (unchanged by design) |
| slow growth, +2 MB/s for 60 s | 5 reports | 5 reports |
| balloon shrinks 1000 → 700 MB | 1 report | 1 report |
| 600 MB/s burst, 700 MB headroom, 20 phases | detection mean 75 ms, max 100 ms | mean 346 ms, max 680 ms |
| 600 MB/s burst, 350 MB headroom (74 % used) | mean 75 ms, max 100 ms | mean 191 ms, max 330 ms |

**Live lab A/B (lab, counts only).** In pb-idle-1 I stopped the system service, then ran each binary for 60 s; both
were built identically:
- unmodified v4.3.19: **4.97 wakeups/s**. The saturated lab stretched each 100 ms sleep to about 200 ms; the
  design rate is 10/s.
- patched: **0.97 wakeups/s**.
- Neither wrote a meminfo update during the idle minute (in-qube `xenstore-watch`: only the initial event).

**Impact.** Per idle qube with spare memory: about 10 → 1–1.5 wakeups/s. For 12 qubes + dom0, up to ~115 fewer
wakeups/s system-wide and about 5–6 ms/s less guest CPU (at 50 µs per wakeup).
- **Caveat:** qubes above 76.9 % of their allocation keep 10/s. On memory-tight machines many qubes hover near that
  line (the user's busy qube: 74.9 %), so savings there are partial.
- Not measured on real hardware with the patch, and no power numbers.

**Alternatives I evaluated and rejected:**
- **PSI trigger on `/proc/pressure/memory`.** It fires only once the qube already stalls in reclaim, i.e. after the
  headroom is gone. It would also need an SELinux policy change, since `selinux/qubes-meminfo-writer.te` confines the
  writer. Possible later as an extra backstop, not as the main signal.
- **`sysinfo()`** (0.1–0.2 µs). It has no page-cache figure, so "used" cannot be computed, and a change in free memory
  alone cannot tell cache growth from real growth.
- **Faster parsing.** At most ~3 µs of the 50 µs per wakeup.
- **Timer slack (`TimerSlackNSec=`).** Only merges wakeups with other timers; it doesn't reduce them. Harmless add-on,
  no data.

**Security argument.** The change is qube-side, plus dom0's own writer reading dom0's own `/proc`. It writes the same
keys, values and thresholds, and qmemman still sanitizes them (`algo.py:37-44`). A compromised qube could already write
any value at any time, so dom0 sees nothing new: no new parsing, channel or privilege. The behaviour change is limited
to how quickly a *stable* qube's own growth is noticed. That delay is capped by its headroom, and the nearly-full range
is unchanged. It doesn't touch isolation, and it slightly lowers, rather than raises, the time resolution of the
existing memory-usage signal.

**Regression risk.** A qube that was idle and not nearly full notices a sudden allocation later: by at most
min(1 s, headroom ÷ 1 GiB/s). Worst case, the qube reclaims some page cache or swaps briefly before qmemman reacts.
This should be checked on real hardware, for example by starting a browser in an idle qube.

**Upstream status.** No issue or PR about the interval; it has been 100 ms since 2010 (git history of the file).

## 2. main / R4.4-devel: `memory/swapinfo` rewritten every tick while no swap is used

This confirms the coordinator's verifier lead independently.

**Code.**
- `qmemman/meminfo-writer.c:15` declares `long prev_used_swap;` (zero-initialised).
- `:100` reads `if (used_swap_diff > used_swap_change_threshold || prev_used_swap == 0) {`.
- `send_to_qmemman()` then writes `memory/swapinfo` at `:128`.

The value 0 means both "not reported yet" and "no swap in use", and qubes normally use no swap. So the clause is true
on every tick and `"0"` is written 10 times a second. History:
- 4575219 "Report swapinfo" (authored 2026-06-25, committed 2026-08-10) introduced the write.
- dbf2372 "Assign previously used swap" (2026-10-06, for #11164) added `prev_used_swap = used_swap;`. When used swap
  is 0, prev stays 0, so the storm continues.

On the dom0 side, qubes-core-admin main creates the key writable by the qube (`qubes/vm/qubesvm.py:3152-3156`) and
reads it only when collecting stats (`qubes/app.py:685-687`). No watch is set, so every write is pure xenstored work
in dom0, plus a wakeup of the qube's xenbus thread.

**Scope.**
- Affected: main and tag **v4.4.0**, built into the R4.4 "devel" current-testing repos (updates-status-devel #1219,
  #1464).
- **Not affected:** branch release4.3, tags v4.3.19 and v4.3.20 (no swapinfo code), the user's real qube (qubes-utils
  4.3.19: its binary contains `memory/meminfo` but no `swapinfo` string) and the lab templates (4.3.19).

**Evidence (Sim + Source).** The harness ran around the unmodified main file:
- 120 s idle: **1200 swapinfo writes = every sample**.
- Swap 0 → 50 MB → 0: **801 writes where 3 are expected**.
- After the fix: 1 and 3.
- The coordinator's verifier saw 50 writes in 50 polls, which is consistent.

**Live lab confirmation.** In throwaway pb-idle-3, dom0 created `memory/swapinfo` exactly as core-admin main's
`create_xs_entries()` does (empty value, owned by the qube); the lab dom0 is R4.3 and lacks it otherwise. I then ran the
main-branch binaries, built from the unmodified and patched sources, and counted 30 s windows from dom0:

| Writer | `memory/swapinfo` writes | dom0 xenstored context switches (whole system, includes other sessions' activity) |
|---|---|---|
| none (baseline) | 0 | 22 (0.7/s) |
| upstream main | **291 (9.7/s)** | **372 (12.4/s)** |
| main + swap fix | 0 | 42 (1.4/s) |
| main + swap fix + back-off | 0 | 94 (3.1/s) |

One idle qube running the main writer adds about 10 xenstore requests/s and about 11 extra xenstored wakeups/s in
dom0.

**Impact once shipped.** 10 extra xenstore requests/s per qube with balancing, plus dom0's own writer: about 130/s into
xenstored for 12 qubes + dom0. Fix #1 would also stop this at idle, but #2 is a bug of its own: it also defeats the
30 MB threshold for this key. Ship it independently.

**Fix.** `patches/vm-idle-qubes-linux-utils-main-0001-swapinfo-every-tick.patch`, 2 lines: `long prev_used_swap = -1;`
and `|| prev_used_swap < 0`. This is the "already reported" marker the coordinator suggested, using a sentinel
instead of overloading 0. Test: `idle: swapinfo reports <= 1` **fails before (got 1200), passes after (got 1)**;
`swap: 3 swapinfo reports (0, 50 MB, 0)` fails before (801), passes after (3).

**Security.** Qube-side only: fewer writes of the same values, dom0 unchanged. **Risk:** none expected.

## 3. Update checks: redundant per-AppVM downloads, and a timer that may fire at unpause

**Code.**
- `qubes-core-agent-linux vm-systemd/qubes-update-check.timer:6-7` sets `OnBootSec=5min`, `OnUnitActiveSec=2d`.
- The service runs `package-managers/upgrades-installed-check`: `:33` `dnf -yq check-update` on Fedora; `:42`
  `apt-get -q update` and `:44` `apt-get -s upgrade` on Debian.
- It is enabled by default in every AppVM, NetVM, ProxyVM and template (`vm-systemd/qubes-sysinit.sh:9-12`).
  Disposables report vm-type `AppVM` (RH: `qubesdb-read /qubes-vm-type` = `AppVM`), so they run it too.
- In dom0, `qubes-core-admin qubes/api/misc.py:127-170` handles each result from an AppVM: it returns early if the
  template is running (`:160`), ignores "no updates" (`:163`), ignores outdated qubes (`:167`), and otherwise sets
  `updates-available` on the template.

**Why it is wasteful.** Every running AppVM of one template downloads the same metadata into its non-persistent root
(gone at the next boot) and computes the same answer. dom0 uses only one *positive* answer, and only while the template
is not flagged yet.

Cost per check on real hardware (5 runs, `systemctl` accounting):

| Measure | Value |
|---|---|
| CPU | 0.85–4.4 s |
| Wall time | 2.6–7.6 s |
| Memory peak | 259–489 MB |
| Download (Fedora `updates` repo metadata) | primary 7.3 MB + updateinfo 2.6 MB + comps 0.3 MB |

The memory peak also makes qmemman move memory to that qube from others.

**Overdue check fires at unpause (live lab).** Qubes 4.3 pauses preloaded disposables after preloading
(`qubes/vm/dispvm.py:730`). Guest monotonic time keeps running while a domain is paused (TSC clocksource), so an
`OnBootSec=5min` timer that comes due during the pause fires as soon as the qube runs again.

Lab test on throwaway pb-idle-3 (fedora-44-xfce, no netvm), using `qvm-pause`/`qvm-unpause`, the same domain
operations dom0 uses for preloading:
- started 02:05:08; timer due 02:10:11; paused 02:05:41; unpaused 02:12:52.94 (dom0 clock);
- `Starting qubes-update-check.service` at **02:12:53.20 (qube clock, 0.26 s after unpause)**;
- it ran 11.2 s wall with a **185 MB memory peak even without network** (DNS failure).

With network, a real check costs 0.85–4.4 s CPU and 259–489 MB (RH numbers above), and it would coincide with the
user's first app start in that disposable. Not tested: an actual preloaded disposable (that needs dom0 feature changes
on a shared template).

**Fix options, keeping "update checks still happen":**
- **(a) Preferred.** At qube start, dom0 writes a qubesdb flag, for example "template already flagged, or checked in
  the last 24 h". `qubes-update-check.service` gets a matching `ConditionPathExists=!` created by qubes-sysinit.
  Data flows dom0 → qube only, so there is no new parsing of qube data in dom0. Every template is still checked at
  least once per period by whichever qube runs first.
- **(b) Spread the load away from boot.** `OnBootSec=15min` plus `RandomizedDelaySec=1h`.
- **(c) Paused qubes, including preloaded disposables.** Make the check not run at unpause: for example, trigger it
  from a timer started when the qube is first used, or have the unpause path re-arm it with a fresh delay.

**Security.** Must not reduce coverage below "each template checked at least once per period while any qube based on
it runs"; update notifications are a protected feature. **Risk:** later notifications in corner cases; option (a) needs
a dom0 change.

**Upstream.** No issue about the redundancy found (#8342 is about the UX of the setting).

## 4. Debian: printer applet runs in every GUI qube; the Qubes code meant to hide it never runs

**Code.**
- `qubes-core-agent-linux init/control-printer-icon.sh:7-15` is the only code that hides `print-applet.desktop` when
  cups is off (line 13).
- It is called only as `ExecStartPost` of cups.service (`vm-systemd/cups.service.d/30_qubes.conf:6`) and from the
  legacy SysV script `vm-init.d/qubes-core:26`.
- The same drop-in gives cups.service `ConditionPathExists=/var/run/qubes-service/cups`. When cups is off, cups.service
  never starts, so the "hide" branch can never execute under systemd.
- The upstream desktop file has `NotShowIn=KDE;GNOME;Cinnamon;`, so the `sed` would work if it ran.
- No autostart drop-in exists for it in `autostart-dropins/`, which already covers blueman, nm-applet, etc.

Qubes packaging pulls it in: `debian/control:64,76` (qubes-core-agent **Recommends** `system-config-printer`).

**Evidence (Lab).** In pb-idle-2, an AppVM with cups off, `/usr/share/system-config-printer/applet.py` ran with
PSS 27,031 kB, RSS 39,432 kB and **Anon 18,084 kB**. Fedora xfce does not run it.

**Fix.** Add `autostart-dropins/print-applet.desktop` containing
`Exec=/usr/lib/qubes/qvm-service-wrapper cups system-config-printer-applet`, exactly like `blueman.desktop`. The
existing `qubes-session-autostart` applies it in every qube type. Alternatively, call `control-printer-icon.sh` from
qubes-misc-post.

**Security:** none affected; it is a tray icon, and it still appears when the user enables cups. **Risk:** none
expected. **Upstream:** no issue found (searched "print-applet", "system-config-printer applet").

## 5. qrexec-agent wakes every second

**Code.** `qubes-core-qrexec agent/qrexec-agent.c:1062` uses `struct timespec timeout = { 1, 0 };` for `ppoll_vchan()`
at `:1085`; the same 1 s timeout is in v4.2.20 and v4.3.15. The only time-based work in the loop is
`expire_trigger_clients()` (`:848-865`, `TRIGGER_CLIENT_TIMEOUT` 5 s at `:95`). Everything else is event-driven:
- SIGCHLD is only unblocked inside `ppoll` (`:1052-1055`).
- The fork-server and trigger file descriptors are polled.
- vchan data arrives by event, and vchan space is signalled too: `libxenvchan_buffer_space()` requests a notification
  (Xen `tools/libs/vchan/io.c:190-196`).

**Evidence.** RH 1.03 wakeups/s lifetime; Lab 1.0/s in every idle qube.

**Fix (`patches/vm-idle-qubes-core-qrexec-agent-idle-timeout.patch`, +42/−2).**
- Compute the timeout from the oldest pending trigger client, and wait with no timeout (NULL) when there is none.
- Block SIGTERM outside `ppoll` like SIGCHLD, so it cannot be missed just before an unbounded wait. qubesdb-daemon
  already uses this pattern (`db-daemon.c:479-496`).
- Children reset their signal mask before exec (`:169-170`, `:570-571`).

**Tests** (clang ASan/UBSan, upstream socket-vchan test suite):
- New `test_idle_wakeups.py`: upstream **6 context switches in 6 s → FAIL**; patched **0 → PASS**.
- Full `qrexec/tests/socket/agent.py` (78 tests): **identical before/after**, 73 passed and 5 failed, the same 5
  stream tests in both runs, so the failures come from this host environment and not from the patch. All 9 trigger
  tests pass, including `test_incomplete_trigger_times_out`.

**Impact:** 1 wakeup/s per qube (12/s for 12 qubes).

**Security.** Qube-side; dom0's qrexec-daemon and policy are untouched. The trigger timeout is still enforced and
SIGTERM still honoured. **Risk:** low. Anything that silently relied on the 1 s re-check would now wait; I found
nothing that does. **Upstream:** no issue found.

## 6. Distro timers re-run at every AppVM boot (`Persistent=true` catch-up)

**Mechanism.** systemd timer stamps live in `/var/lib/systemd/timers` on the root filesystem, which AppVMs and
disposables take from the template at each boot. Templates are rarely started, so their stamps are usually older than
the last calendar slot. As a result, every AppVM boot runs these timers again, either immediately or after their random
delay.

**Lab observations right after boot:**
- Fedora: `unbound-anchor` (network fetch of the DNSSEC root key) and `raid-check` (mdadm; qubes have no md devices)
  ran at boot; `logrotate` and `fstrim` were due within 18 and 42 min.
- Debian: `dpkg-db-backup` and `e2scrub_all` ran at boot, `anacron` at +3 min; `logrotate`, `fstrim` and `man-db`
  were due within 13 min, 37 min and 1 h 42 min.
- RH journal: logrotate at +31 min, fstrim at +41 min.

Qubes already disables some timers (`vm-systemd/75-qubes-vm.preset:68` dnf-makecache, `:86-87` apt-daily*). In
non-persistent qubes, the outputs of dpkg-db-backup (`/var/backups`), unbound-anchor (`root.key`) and the man-db index
are thrown away at shutdown, and e2scrub_all/raid-check have nothing to check. Per-run cost was not quantified; it is
small but repeats at every boot.

**Fix.** Drop-ins with `ConditionPathExists=/run/qubes/persistent-full` for `raid-check.service`,
`e2scrub_all.service`, `dpkg-db-backup.service`, `unbound-anchor.service`, and on Debian `man-db.service`. Keep
logrotate (it bounds logs in long-running qubes) and fstrim (it returns `/rw` space to dom0's thin pool).

**Security.** Templates keep refreshing the DNSSEC anchor, which AppVMs inherit as they already do after every reboot.
The other units are maintenance whose results are discarded. **Risk:** low.

**Upstream.** #10599 (open, affects-4.3) reports the same mechanism, "trigger too often / not often enough", and
suggests moving the stamp directory to the private volume. That fixes the timing generally; the drop-ins above
additionally stop work whose results are thrown away. The two are complementary. This section adds the concrete
list of timers that re-run at boot in the default Fedora and Debian templates.

## 7. GUI agent wakes every second (vchan liveness check)

`qubes-gui-agent-linux gui-agent/txrx-vchan.c:88` calls `poll(fds, nfds, 1000)` in a loop (`:110-115`, called from
`vmside.c:3138`). The timeout exists only to re-run `libvchan_is_open()`, whose "slow check in case of domain destroy"
(`qubes-core-vchan-xen vchan/io.c:264-275`) is needed because a GUI daemon killed without `libvchan_close()` does not
signal the event channel. A normal close notifies immediately.

**Evidence:** Lab 1.0 wakeups/s.

**Option:** use 10 s, as qubesdb-daemon does (`db-daemon.c:477`). The cost is up to 10 s slower reconnection after a
GUI daemon *crash*. That is the GUI owner's decision, so I did not prototype it. **Security:** qube-side only.

## 8. icon-sender memory

`window-icon-updater/icon-sender` is Python with asyncio and xcffib; xcffib's cffi ABI mode runs pycparser at import.

RH import breakdown (anonymous memory, cumulative):

| After importing | Anon |
|---|---|
| bare interpreter | 3.3 MB |
| + struct, logging, time | 7.3 MB |
| + asyncio | 11.0 MB |
| + xcffib | 15.2 MB |
| + xproto | 15.9 MB |

Live processes: 16.5 MB anon in freshly booted lab qubes, but **30.6 MB (anon + swap) after 8.1 days** on RH.

Possible growth causes, **unverified**:
- `window_queue` (`:68`, `:315-320`) gets every new top-level window and loses it only on MapNotify. With no
  DestroyNotify handling, windows destroyed before being mapped stay forever.
- `ChangeWindowAttributesChecked` cookies (`:78`, `:281`) are never checked, so libxcb may keep errors for windows
  that are already gone.
- Large temporary tuples in `get_icons()` (`:243`) may fragment the heap.

**Cheap fix:** discard on DestroyNotify and use the unchecked request with error handling. **Bigger fix:** move icon
sending into the C gui-agent. A live leak test (create/destroy unmapped windows, watch RSS) is still to do.
**Security:** qube-side only.

## 9. Fedora: abrt in every qube

abrtd and abrt-dump-journal-core/-oops/-xorg run in every Fedora qube: ~8.5 MB anon (Lab 8,476 kB; RH 8,656 kB
anon + swap) and about 0 wakeups. They come in through the template's comps groups
(`qubes-builder-rpm template_rpm/packages_fedora_xfce.list`: `@core @standard @hardware-support @xfce-desktop …`; the
exact group was not verified). Qubes disables abrtd only for minimal-netvm/usbvm
(`vm-systemd/abrtd.service.d/30_qubes.conf`). In AppVMs and disposables abrt stores crash data on the non-persistent
root, and the xfce template has no abrt GUI.

**Option:** add `ConditionPathExists=/run/qubes/persistent-full` drop-ins, or `--exclude=abrt*` in the template build.
**Security:** abrt is crash reporting, not a security control, and the journal and coredump records remain. Users lose
the in-qube crash list, which disappears at reboot anyway. Owner decision.

## 10. Debian small items

- **haveged.** Enabled by the Qubes preset (`75-qubes-vm.preset:110`), Recommended (`debian/control:68`) and listed in
  `template_debian/packages_trixie.list`. Lab: 0.5 wakeups/s and 3.2 MB anon.
  - Why it is unnecessary: kernels from 5.4 on collect jitter entropy themselves, and from 5.18 on `/dev/random`
    never blocks after init. Qubes also seeds every qube with 64 random bytes from dom0 at boot
    (`qubes-core-admin qubes/vm/qubesvm.py:3184` → `vm-systemd/qubes-random-seed.sh`). On the 6.x VM kernel it adds
    nothing.
  - Proposal: drop the preset and Recommends for Debian ≥ 12. Coordinate with the open entropy discussions #673 and
    #4169 ("consider installing jitterentropy-rngd"), since maintainers treat entropy daemons as a design question.
    This is the lowest-value item in this report.
- **wpa_supplicant.service.** Enabled by the Debian package default in every AppVM, which has no Wi-Fi: 3 MB PSS. The
  Qubes preset disables only `wpa_supplicant@.service` (`:59`). Proposal: `disable wpa_supplicant.service`.
  NetworkManager in sys-net should still start it over D-Bus (`SystemdService=`), but **that is not verified**.
- **xiccd** (colord client; colord is already disabled, `:58`): 1.6 MB PSS. Low priority.
- **polkit-mate agent:** keep. It matters if a user removes passwordless root.

## Not recommended / trade-offs

- **xfsettingsd: 11.5–14.6 MB anon per xfce qube** (Lab; RH 11.5 MB anon + swap). Qubes starts `xsettingsd`
  (`appvm-scripts/etc/X11/Xsession.d/25xdg-qubes-settings:18-23`) and then replaces it with `xfsettingsd --replace`
  (`60xfce-desktop:37-42`). xfsettingsd applies the per-qube xfce appearance settings, so removing it changes behaviour
  users may rely on. Possible: start it only when the qube has customized xsettings. UX decision.
- **kcompactd proactive compaction:** 2.0 wakeups/s per idle lab qube (0.69/s on busy RH).
  `vm.compaction_proactiveness=0` would remove it, at a cost in huge-page availability. Small gain, so no
  recommendation.

## Checked, no problem found

- **qubesdb-daemon:** 10 s timeout (`daemon/db-daemon.c:477,496`); RH 0.10 wakeups/s.
- **qrexec-fork-server:** blocks with no timeout; RH 0.10/s (activity).
- **Background `sleep` loops in core-agent:** all are bounded waits at boot or shutdown (`init/functions:19,113,146`,
  `qubes-sysinit.sh:16-18`); `qubes-session` ends in `sleep inf`.
- **journald:** Qubes ships no config. RH journald is at 0.01 wakeups/s, with 3,802 lines in 8 days. Lab journald noise
  comes from the lab's kernelopts.
- **systemd-oomd:** 0.8 wakeups/s and ~1 MB; it protects against thrashing. Keep.
- **xendriverdomain (`xl devd`):** needed in any qube that may back `qvm-block` devices; ~0 wakeups, 1.2 MB PSS.
- **systemd-homed (Fedora):** 1.4 MB and ~0 wakeups. Could be preset-disabled; trivial.
- **at-spi2-registryd:** 0.72/s on busy RH, below 0.3/s in the idle lab. It serves accessibility, so keep.
- **VM kernel config:** `HZ=1000`, but the tick stops when idle, so it costs nothing at idle. `PREEMPT=y`
  (`config-qubes:160`); PSI on; `INIT_ON_FREE_DEFAULT_ON=y` (`:50`) is a security setting, keep.
  `MEM_ALLOC_PROFILING` is built but off by default (`:193-194`); only the lab turns it on.
- **xen-balloon:** selfballooning no longer exists. The balloon thread runs 0.4/s in the idle lab and 3.3/s on busy RH,
  following qmemman target changes.
- **Pre-existing undefined behaviour, not a performance issue:** `meminfo-writer.c:49` loads 8 bytes through
  `*(unsigned long long *)ptr` at unaligned offsets. UBSan flags it; it is harmless on x86-64 and the patches leave it
  alone (could use `memcpy`).
- **Lab artifacts excluded:** `qubes-ci-xsession-errors.service` (`tail -F`, 1 wakeup/s, not package-owned), the lab's
  default kernelopts, and lab saturation.

## Not done / limits

- The live tests for #2 and #3 ran after the lab recovered. The #3 pause test used `qvm-pause`/`qvm-unpause` on a
  normal AppVM, not a real preloaded disposable.
- No real-hardware run of the patched binaries, and no power measurements.
- I did not run Fable or Gemini adversarial reviews; findings #1, #2 and #5 should get one.
