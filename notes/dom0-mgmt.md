# AREA `dom0-mgmt` — idle and per-operation cost of the dom0 management stack

Scope: qubesd (qubes-core-admin), qmemmand (`qubes/qmemman`, `qubes/tools/qmemmand.py`),
qrexec-policy-daemon (qubes-core-qrexec), the Admin API client library (`qubesadmin`),
virtxend + libxl (qubes-core-libvirt), xenstored, xenconsoled (qubes-vmm-xen packaging) and the
dom0 `meminfo-writer` instance.

Reviewer: subagent `dom0-mgmt`, 2026-12-08. Sources: upstream `main` at the commits in
`notes/upstream-commits.txt` (qubes-core-admin `73933dd`, qubes-core-admin-client `9bd168a`,
qubes-core-qrexec `af10573`, qubes-desktop-linux-manager `61f1abe`, qubes-linux-utils `caf6beb`),
plus qubes-core-admin `release4.3` (`16d5a73`, version 4.3.53), which is byte-identical to the
code installed in the lab dom0 for the files that matter here (`qmemman/systemstate.py`,
`storage/lvm.py`). Xen console code: xen `stable-4.19` `tools/console/daemon/io.c`.

Evidence tiers used below (never mixed up):
- **REAL-HW** — read-only observation inside `disp4869`, a disposable qube on the user's real
  Qubes OS 4.3 machine (kernel 7.3.4, 4 vCPUs). It can see only its own memory target, its own
  meminfo and its own kernel threads, not dom0.
- **LAB-LIVE** — read-only observation of the shared nested lab dom0 (Qubes 4.3.2, qubes-core-dom0
  4.3.53, libvirt 10.5.0, Xen 4.19.6, nested in KVM). Counts are meaningful, absolute times and
  CPU % are inflated by nesting ("lab only"). The lab was shared with other reviewers' tests;
  only the quiet windows are used for idle numbers.
- **LAB-DRYRUN** — the installed qmemman decision code run read-only on the live lab state.
- **UNIT** — pytest on AWS against the real source (pre-fix failing, post-fix passing).
- **MODEL** — standalone simulation driving the unmodified qmemman algorithm. Indicative only.
- **SOURCE** — code reading only.

No dom0 service was restarted or reconfigured; no qube was created (none was needed).

---

## Ranked findings

| # | Component | Finding (plain English) | How proven | Typical-desktop impact | Fix |
|---|-----------|------------------------|------------|------------------------|-----|
| 1 | qmemman | Memory balancing keeps moving memory back and forth between qubes: each 30 MB change in one qube's usage re-targets **every** qube, and the qubes' balloon drivers burn CPU following it | REAL-HW + SOURCE + MODEL | measured in one busy qube: 0.8–1.8 target changes/s; 7.9 GiB of balloon movement in 5 min for a net change of −0.3 GiB; `xen-balloon` kthread 1.2–3 % of a vCPU (1.7 % over the 5 min, 1.9 % average over 8 days); MODEL: one 60 MiB swing moves 250–450 MiB system-wide | design proposal (hysteresis / scaled threshold), **not verified**; upstream issues #9227, #11121 open |
| 2 | qmemman | When the qubes are all at their maxmem and Xen still has free memory, every meminfo update rewrites the **same** target into every qube (and 2 hypercalls per qube) | LAB-LIVE + LAB-DRYRUN + UNIT + MODEL | lab: 14 such rebalances/min at idle, 100 % of the 9 xenstore writes each were no-ops; MODEL: 100 % no-ops for 32 GB with 6 balanced qubes and 64 GB with ≤10 (depends on maxmem and usage) | patch `0001` (+ tests), safe |
| 3 | qubesd (R4.3 only) | `get_power_state()` asks libvirt 6 times per running qube; `admin.vm.List` therefore costs ~6 RPCs per running qube, paid by every `qvm-*` command and every qrexec system-info rebuild | LAB-LIVE + UNIT | lab: 74–90 ms and 326 virtxend context switches per `admin.vm.List` (27 qubes, 11 running) = ~40 % of a `qvm-prefs` run; explains the "virtxend 41 wakeups/s" lead | R4.3 patch `0001-vm-...` (+ tests); main already caches state |
| 4 | qubesadmin / qui-disk-space | Clients ask the power state one qube at a time (`admin.vm.CurrentState`, ~9 libvirt RPCs per running qube on R4.3) although `admin.vm.List` already returned it; volume properties re-fetch `Info` on every attribute | LAB-LIVE | qui-disk-space: 64–79 API calls every 120 s (27 `CurrentState`); `qvm-volume list`: 874 calls / 1.26 s for 120 volumes | proposals (client-only) |
| 5 | qmemman | Every rebalance re-reads `static-max` of every qube although it is ignored when `hotplug-max` exists | LAB-LIVE + UNIT | lab: 28 → 19 xenstore round trips per rebalance (14 domains, 9 with hotplug) | patch `0002` (+ test), safe |
| 6 | qmemmand | The request-socket thread wakes every 0.5 s only to check for a shutdown that never comes | LAB-LIVE (syscall sampling) + UNIT | 2 wakeups/s in dom0, forever | patch `0003` (+ test), safe |
| 7 | qubesd storage (LVM) | Reading volume/pool usage may run `lvs` **synchronously** inside qubesd's event loop | LAB-LIVE + SOURCE | ≤ once per 30 s when usage is queried (qui-disk-space: every 120 s); `lvs` 40 ms in the lab (93 LVs), longer with many LVs (unverified) | proposal |
| 8 | qui-domains ↔ `admin.vm.Stats` | The domains widget keeps the 3-second stats stream open even while its menu is closed | LAB-LIVE + SOURCE | R4.3: 1 hypercall + N events every 3 s (~0.33 qubesd + 0.33 widget wakeups/s); `main` adds 2 xenstore reads per running qube per tick | proposal |
| 9 | qubesd device ext | Polls a task at 10 Hz while a device-attach confirmation dialog is open | SOURCE | only while the dialog is open | trivial proposal |

"Checked, no problem found" items (xenconsoled, xenstored, virtxend idle, qrexec-policy-daemon,
qubes.xml saving, Admin API transport, dom0 meminfo-writer accounting) and the verification of
the lab baseline leads are at the end.

---

## 1. qmemman: balance churn re-targets every qube on every meminfo update (REAL-HW)

**Code (main 73933dd; identical in release4.3):**
- Every running qube's `meminfo-writer` polls `/proc/meminfo` every 100 ms and writes
  `memory/meminfo` when used memory moved by more than 30 000 KiB
  (`qubes-linux-utils qmemman/meminfo-writer.c:79-92`, `qubes-meminfo-writer.service:8`).
- qmemmand watches every qube's `memory/meminfo` (`qubes/tools/qmemmand.py:122-126`) and runs a
  full `do_balance()` for each update (`qmemmand.py:146-169` → `systemstate.py:387-397`).
- `algo.balance_when_enough_mem()` (`algo.py:109-174`) gives each qube
  `pref + share × total_available`, i.e. `target_i = pref_i × T/P` (T = memory being balanced,
  P = sum of prefs, pref = 1.3 × used). A change δ in one qube's usage therefore changes **every**
  qube's target; the total movement is about `2 × 1.3 δ × T/P × (1 − share)`.
- `is_balance_req_significant()` (`systemstate.py:401-435`) only requires total movement plus
  `|xenfree − 50 MiB|` to exceed `MIN_TOTAL_MEMORY_TRANSFER = 150 MiB` (`systemstate.py:42`), or a
  qube below its pref to gain >15 MiB. With a 30 MiB meminfo granularity and T/P ≳ 1.7 (MODEL)
  every update qualifies.
- `do_balance()` then calls `mem_set()` for **every** qube in the request list
  (`systemstate.py:511-549`): two hypercalls, a `memory/target` write (fires the qube's balloon
  watch) and, for hotplug qubes, a `static-max` write.

**REAL-HW evidence (this disposable qube on the user's machine; `xenstore-watch memory` +
`xenstore-read`, `/proc/<xen-balloon>/stat`; raw traces in
`dom0-mgmt/evidence/rh-target-watch.txt`, `rh-t2.txt`, `rh-5min.*`):**

| window | target writes to this qube | gross balloon movement | net change | xen-balloon CPU |
|--------|---------------------------|------------------------|------------|-----------------|
| 120 s  | 221 (1.84/s); 221 static-max writes; 110 own meminfo writes | 8 030 MiB (mean \|Δ\| 37 MiB, max 251 MiB) | 467 MiB | — |
| 60 s   | 49 (0.82/s) | 1 076 MiB | — | 0.69 s = **1.15 % of a vCPU** |
| 60 s (earlier) | — | — | — | 1.80 s = **3.0 %** |
| qube lifetime (8.1 days) | — | — | — | 13 540 s = **1.9 % average** |
| 300 s  | 315 (1.05/s); 141 own meminfo writes | 7 893 MiB | −302 MiB | 5.15 s = **1.72 %** |

- Only 1 of 220 (120 s) and 22 of 314 (300 s) target changes were no-ops: on this machine the
  targets really change (it is not the "all qubes at maxmem" case of item 2).
- 120 s: 109 rebalances followed this qube's own meminfo update (mean \|Δtarget\| 60.7 MiB) and
  **111 did not** (mean 12.7 MiB); 300 s: 118 own (48.9 MiB) vs **196 not own** (10.8 MiB). The
  "not own" writes are other qubes' rebalances reaching this qube (fan-out); from inside a qube
  they cannot be told apart from VM-start ballooning (`do_balloon`), so treat the split as
  approximate.
- Back-and-forth: 120 s trace, 10 s windows: gross 200–1 458 MiB vs net −47…+134 MiB (~94 %
  cancels); 300 s trace: Σ gross 7 894 MiB vs Σ \|net per 10 s\| 2 492 MiB (68 % cancels within 10 s).
- Cost per MiB in the guest: 0.69 s / 1 076 MiB (60 s) and 5.15 s / 7 893 MiB (300 s) ≈ **0.65 ms
  of guest kernel CPU per MiB ballooned** (page allocation/reclaim, zeroing — sysfs
  `scrub_pages=1` here — and hypercalls). The kthread total also contains all other ballooning
  (VM starts), so per-MiB is an upper bound for pure churn. Xen-side scrubbing and dom0 costs are
  not visible from here.
- This qube is busy (an AI coding agent); it is one data point, not "typical". Rebalances write
  every balanced qube, so a quiet qube on the same machine still receives the ~0.65–0.9/s
  rebalances caused by others.

**MODEL (unmodified algorithm, one busy qube alternating ±δ, all qubes follow targets
instantly; `dom0-mgmt/work/tests/model_fanout.py`):**

| RAM | balanced qubes | T/P | δ | significant | writes/event | balloon movement/event |
|-----|---------------|-----|---|-------------|--------------|------------------------|
| 16 GiB | 6 | 1.89 | 60 MiB | 200/200 | 7 | 269 MiB |
| 32 GiB | 10 | 2.56 | 35 MiB | 200/200 | 11 | 212 MiB |
| 32 GiB | 10 | 2.56 | 60 MiB | 200/200 | 11 | 363 MiB |
| 32 GiB | 16 | 1.71 | 60 MiB | 200/200 | 17 | 257 MiB |
| 64 GiB | 16 | 3.46 | 60 MiB | 200/200 | 17 | 447 MiB |
| 16 GiB | 10 | 1.25 | 35 MiB | 0/200 | 0 | 0 |

So a 60 MiB swing in one qube moves 250–450 MiB of memory across the system, and machines with
**more** spare RAM churn **more** (amplification ∝ T/P). At the measured ~0.65 ms/MiB this would
be in the order of 0.15–0.3 s of guest CPU per event system-wide (MODEL × REAL-HW cost; not
measured end-to-end). Caveat: the user's machine itself looks close to fully committed (this
qube's target is only ~5 % above its pref = 1.3 × used), so there the "qube below its pref gains
>15 MiB" fast path and the `|xenfree − 50 MiB|` term probably trigger most rebalances; the model
does not reproduce that machine. One minute of qmemman at `log-level = 10` on such a machine would
show which branch of `is_balance_req_significant()` fires (not done: no dom0 access to it).

**Why it is waste:** most of the memory handed out is surplus page-cache bonus (target above
pref), and it is taken back seconds later. The guest pays page reclaim + zeroing to give it back
and the qube loses page cache it may need again.

**Proposed fix (design, NOT verified — needs maintainer tuning and HW measurement):**
1. Do not re-spread *surplus* for small changes: only rebalance immediately when some qube is
   below its pref or Xen free memory is below the reserve (both already have fast paths); for
   surplus-only redistribution require an accumulated drift proportional to the balanced memory
   (e.g. `max(150 MiB, 2 % of T)`) instead of the fixed 150 MiB from 2010. MODEL: with a 300–600
   MiB threshold the oscillation above produced 0 rebalances and no qube ever went below its pref.
2. Optionally make decreases lazy (shrink a qube only if its lower target persisted for a few
   seconds). Replaying this qube's REAL-HW target traces with a "decrease only after L seconds"
   filter: L = 5 s → −38 % / −43 % gross movement (120 s / 300 s trace), 10 s → −56 % / −63 %,
   30 s → −90 % / −80 % (single-qube approximation that ignores where the held memory would
   otherwise have gone).

**Security argument:** qmemman runs in dom0 and parses only the qube-owned `memory/meminfo` key
(digits only, `algo.py:37-44`); none of the proposals touches parsing or permissions
(`memory/target`, `static-max`, `hotplug-max` are dom0-owned, read-only for the qube: `(n0,r5)`
verified in the lab). The Xen free-memory reserve and the "qube below pref" fast path stay, so no
qube can starve another more than today. By design the target a qube receives already depends
on the other qubes' usage (REAL-HW: 111 of 220 and 196 of 314 target changes here were not
triggered by this qube); the proposals make such re-targets rarer and coarser and add no new
information flow. No change to page scrubbing.

**Regression risk:** medium (behavioural change of the balancer: slower redistribution of
surplus cache; must be checked against VM start latency (`do_balloon`, separate path, unchanged),
preloaded disposables and low-memory machines).

**Upstream:** QubesOS/qubes-issues#9227 ("`xen-balloon` consumes 15-30%+ CPU on idle", open,
needs diagnosis) and #11121 ("qmemman constantly tries to give memory…", open; maintainer could
not reproduce). The amplification analysis above (∝ T/P, worse with more free RAM) matches the
"if there is enough free memory" condition in #11121 and may help diagnosis.

---

## 2. qmemman rewrites unchanged targets when free memory cannot be assigned (patch 0001)

**Code:** `systemstate.py:430-433` adds `abs(xenfree − XEN_FREE_MEM_LEFT)` to the significance
test. When every balanced qube is already at its maxmem, the leftover free memory can never be
assigned, so this term keeps every balance "significant", and `do_balance()`
(`systemstate.py:547-549`) re-sends the identical target to every qube.

**LAB-LIVE:** `xenstore-watch /local/domain` for 60 s at idle: 14 meminfo updates (12 from
sys-whonix, 2 from dom0) → 14 rebalances, each writing `memory/target` of 5 domains and
`static-max` of 4. All values identical: every balanced qube was at maxmem
(sys-firewall/sys-whonix 4000 MiB, pb-* 1500 MiB, dom0 4096 MiB) while Xen had 7.8 GiB free.
**LAB-DRYRUN** (`tools/qmm_dryrun.py`, installed qmemman code, read-only, no writes possible):
`xenfree=2675 MiB reqs=8 significant=True identical_to_last_target=8`, decision cost 10–13 ms
(lab only; dominated by 2 xenstore reads per domain at 337 µs each in the nested lab).
**MODEL:** 100 % of target writes are no-ops for 32 GiB with 6 qubes and 64 GiB with ≤10 qubes.

Each no-op write still fires the qube's balloon watch (SOURCE, Linux `xen-balloon.c`
`watch_target()`: xenwatch thread + a `memory/target` read + balloon thread wake-up in the qube)
and costs dom0 two hypercalls and 1–2 xenstore writes per qube.

**Fix (patch `patches/qubes-core-admin-main/0001-qmemman-do-not-re-send-unchanged-memory-targets.patch`,
4 lines):** skip `mem_set()` when `mem == dom.last_target`. The wait-for-free-memory loop and
stuck-domain handling are unchanged and the available-memory file is still written.

**UNIT:** `tests/test_qmemman_noop.py` — pre-fix: fails (`unchanged targets were rewritten to
xenstore`, with the preconditions "all requests equal last_target" and "balance significant"
asserted); post-fix: passes; regression guard "changed targets are still written" passes before
and after. Upstream `qubes/tests/qmemman.py`: 7 passed with the patch (main and release4.3).

**Impact:** typical 8–20-qube desktop with 32–64 GB: removes N target writes + N static-max writes
+ 2N hypercalls and N guest wake-ups per meminfo update (lab: 14 updates/min idle, more with busy
qubes). No effect on machines whose memory is fully distributed (item 1).

**Security:** computed targets are unchanged; only identical rewrites are dropped. Keys are
dom0-owned (qube cannot change them, so there is nothing to "restore"). The only behavioural
difference: a qube whose balloon driver gave up reaching an unchanged target is no longer re-kicked
by identical rewrites (Linux retries on its own: `retry_count`/`max_retry_count`); qmemman's
own stuck-domain logic is unchanged. Invariants 1–4 untouched.
**Regression risk:** low. **Upstream:** related to #11121 (paused-domain part already fixed by
`2c2e04e`/`d9fb667`).

---

## 3. R4.3: `get_power_state()` makes 6 libvirt round trips per running qube (R4.3 patch 0001)

**Code:** `release4.3 qubes/vm/qubesvm.py:2467-2480` calls `libvirt_domain.state()` once per
comparison (up to 5 times) after `isActive()`; nothing is cached in R4.3. `admin.vm.List`
(`api/admin.py vm_list`) calls it for every qube, `admin.vm.CurrentState` once more and also does
`memoryStats()` + `info()` RPCs (`get_mem`, `get_cputime`), and the qrexec
`SystemInfoCache` rebuild (`api/internal.py:111-160`) calls it for every qube after each
start/stop. Halted qubes never defined in libvirt cost a failing `lookupByUUID()` each time.
`main` (R4.4) replaced this with a cached state (`bec2137` "Cache libvirt domain state",
`68ead88`), not backported to R4.3.

**LAB-LIVE (raw `qubesd.sock` calls, `tools/apitime.py`, `tools/burst.py`; 27 qubes, 11 running):**

| call | latency (median) | virtxend context switches per call | qubesd CPU per call |
|------|------------------|-----------------------------------|---------------------|
| `admin.vm.List` (all) | 74–90 ms | 326 | 13.5 ms |
| `admin.vm.List` (one running qube) | 8.2 ms | 28 | 2.0 ms |
| `admin.vm.CurrentState` (running) | 13.4 ms | 50 | 2.4 ms |
| `admin.vm.CurrentState` (halted) | 4.9 ms | 16 | 1.2 ms |
| `admin.vm.property.Get` | 1.1 ms | 0 | 0.6 ms |

Per libvirt RPC (read-only connection, lab): `state` 0.76 ms, `isActive` 0.75, `info` 0.87,
`memoryStats` 0.96, failing `lookupByUUID` 0.83 ms. Client view (`tools/apicount.py`): `qvm-prefs
VM PROP` = 2 API calls, `admin.vm.List` 83 ms of the 0.20 s wall time; `qvm-run --no-autostart`
and `qvm-check --running` likewise start with an 80 ms `admin.vm.List`; `qvm-ls` = 1 List + 27
`property.GetAll` (0.43 s wall).

**Fix (`patches/qubes-core-admin-release4.3/0001-vm-query-libvirt-domain-state-once-in-get_power_stat.patch`):**
take one `state()` snapshot after `isActive()`. Running qube: 6 → 2 RPCs; estimated `admin.vm.List`
saving in this lab ≈ 11 × 4 × 0.76 ms ≈ 33 ms of 74–90 ms (estimate from the per-RPC benchmark;
not deployed — qubesd was not restarted).
**UNIT:** `tests/test_r43_power_state.py` (7 states): pre-fix 5 fail (e.g. Running:
`['isActive','state','state','state','state','state']`), post-fix 7 pass with identical return
values. R4.3 suites `qubes/tests/{qmemman,vm/qubesvm,vm/adminvm,api_internal,app}.py`: 152 passed /
8 failed / 10 skipped both before and after (the 8 failures are environment-related
`app.py TC_90_Qubes.test_20x_remove_*`, unrelated).

**Impact:** latency of every `qvm-*` command, salt/updater loops and the first qrexec call after
any qube start/stop (system-info rebuild); idle CPU only through periodic callers (item 4). Real-HW
RPCs are cheaper than nested-lab ones (not measured on HW).
**Security:** read-only queries; the returned state is a single consistent snapshot (the old code
could even mix two different snapshots). No validation or policy change.
**Regression risk:** very low. **Upstream:** fixed differently in `main` (R4.4 dev, 4.4.1) as part
of the server-side caching work behind QubesOS/qubes-issues#10773 (closed 2026-11-16 after testing
on 4.4.1); not in `release4.3` (4.3.53). This one-line-scope change is a low-risk R4.3 backport
candidate.

---

## 4. Admin API client over-fetching (qubesadmin, qui-disk-space, qvm-volume)

**Code:**
- `qubesadmin/app.py:101-105`: when the client cache is off (all CLI tools, qui-disk-space), the
  power state returned by `admin.vm.List` is dropped, so `vm.is_running()` issues
  `admin.vm.CurrentState` per qube (`qubesadmin/vm/__init__.py:200-255`), which on the server also
  computes memory (`memoryStats` RPC) and CPU time (`info` RPC) that the caller discards.
- `qui/tray/disk_space.py:31-70` (VMUsageData) runs every 120 s (`:375`) and calls
  `vm.is_running()` for every qube; its qapp never enables the cache (no EventsDispatcher).
- `qubesadmin/storage.py:90-101,154-171`: every `Volume.size` / `.usage` / … access re-fetches
  `admin.vm.volume.Info` (`force=True`).

**LAB-LIVE (`tools/diskspace_count.py`, `tools/apicount.py`):** one qui-disk-space refresh = 64–79
calls / 0.27–0.41 s of qubesd time, of which 27 × `CurrentState` = 217 ms. Taking one `admin.vm.List`
snapshot with states per refresh (enable the client cache for the refresh, then disable it) gave
30–56 calls with 0 `CurrentState`. `qvm-volume list`: 874 calls (722 × `volume.Info`, 6 per
volume), 1.26 s.

**Proposed fixes (client-only):** qui-disk-space: do each refresh with a short-lived
`qubesadmin.Qubes()` that has `cache_enabled = True` (one `admin.vm.List` with states, discarded
after the refresh). On `main` toggling `qapp.cache_enabled` around the refresh is equivalent
because the setter invalidates all caches when switched off (`qubesadmin/app.py:239-245`); the 4.3
client (4.3.36) has no such setter, so use the short-lived object there. Alternatively use an
EventsDispatcher like the other widgets. `qvm-volume list` / qui-disk-space: fetch `Info` once per
volume per listing (`_fetch_info(force=False)` within one listing).
**Security:** dom0-side clients only; same API calls and policy; the snapshot lives for one refresh
(no stale state across refreshes). **Regression risk:** low. **Impact:** removes 27 `CurrentState`
calls (~150 libvirt RPCs on R4.3, estimated from the per-call virtxend context-switch counts in
item 3) every 2 minutes and cuts `qvm-volume list` from 874 to ~270 calls (722 → 120 `Info`).

---

## 5. qmemman re-reads `static-max` although `hotplug-max` wins (patch 0002)

**Code:** `systemstate.py:140-149` reads both keys for every domain on every rebalance;
`static-max` is ignored when `hotplug-max` exists. **LAB-LIVE:** 14 domains, 9 with
`hotplug-max` → 28 → 19 xenstore round trips per rebalance (337 µs each in the nested lab).
**Fix:** read `static-max` only if `hotplug-max` is absent
(`patches/qubes-core-admin-main/0002-…`). **UNIT:**
`test_refresh_reads_static_max_only_without_hotplug_max` fails pre-fix (3 static-max reads),
passes post-fix (only the non-hotplug domain), and `mem_max`/`use_hotplug` results are asserted
unchanged. **Security:** same keys, same parsing, dom0-owned; identical result. **Risk:** very low.

---

## 6. qmemmand wakes up twice a second for nothing (patch 0003)

**Code:** `qubes/tools/qmemmand.py:333` `threading.Thread(target=server.serve_forever)` — default
`poll_interval=0.5` only serves to notice `shutdown()`, which qmemmand never calls.
**LAB-LIVE:** `/proc/<tid>/syscall` sampling: thread 3371 always in `poll(fd=listening socket,
timeout=500)`, 2.00 wakeups/s in every window. **Fix:** `serve_forever(poll_interval=None)`.
**UNIT:** `tests/test_qmemmand_idle.py` runs the real `qmemmand.main()` with stubbed Xen bindings:
pre-fix 6 wakeups in 3 s (fail), post-fix 0 (pass) and the server still answers a request.
**Security:** same socket, same permissions, same handler. **Risk:** very low (process exit is
by signal, unaffected). **Impact:** −2 wakeups/s in dom0 on every system.

---

## 7. LVM usage refresh blocks qubesd's event loop

**Code:** `ThinPool.usage` / `ThinVolume.usage` (`storage/lvm.py:204-211, 880-886`) call
`refresh_cache()` (`:1007-1010`), which, if the cache is older than 30 s, runs `init_cache()`
(`:298-315`) = synchronous `subprocess.Popen(lvs).communicate()` inside the asyncio loop.
Callers: `admin.vm.volume.Info` (`api/admin.py:476-510`), `admin.pool.UsageDetails` (`:952-972`).
**LAB-LIVE:** the exact `lvs` command takes 40 ms (93 LVs); the 9 `pool.UsageDetails` calls of a
qui-disk-space refresh took 52 ms in total when one of them had to run `lvs`, 15 ms when cached. Duration on systems with hundreds of
LVs: unverified. **Proposal:** add an async `refresh_cache_coro()` (age check + existing
`reset_cache_coro()`) and await it in the two handlers before reading usage.
**Security:** same data, no validation change. **Risk:** low. **Impact:** latency spike for all
concurrent Admin API / qrexec-policy calls at most once per 30 s.

---

## 8. qui-domains keeps the `admin.vm.Stats` stream open permanently

**Code:** `qui/tray/domains.py:1401-1414` starts the Stats dispatcher at startup; qubesd loops every
`stats_interval` (3 s, `app.py:1313-1319`; `api/admin.py:2653-2676`). R4.3 (`app.py:367-440`
installed): one `domain_getinfo(0,1024)` + N events per tick. `main` (`app.py:588-605`): plus
`memory/meminfo` and `memory/swapinfo` xenstore reads per running qube per tick.
**LAB-LIVE:** quiet-window qubesd `epoll_wait` timeouts were 3000/2840/1840/840 ms, i.e. the
Stats tick is qubesd's only periodic timer besides the libvirt keepalive; qui-domains 0.33
wakeups/s; `domain_getinfo(0,1024)` 88 µs (lab).
**Proposal:** subscribe to `admin.vm.Stats` only while the menu is shown (desktop-linux-manager).
**Security:** same API, same policy. **Risk:** low (first values appear ≤3 s after opening).
**Impact:** small on R4.3 (~0.7 wakeups/s across qubesd+widget); on R4.4 avoids 2N xenstore reads
every 3 s (N = 15 → 10 xenstored requests/s).

## 9. Minor

- `qubes/ext/utils.py:254-255`: `while not socked_call.done(): await asyncio.sleep(0.1)` while a
  device-attach confirmation dialog is open; `await socked_call` is equivalent. Impact only while
  the dialog is open.
- libvirt keepalive between qubesd and virtxend on a local unix socket: virtxend `ppoll` timeout
  4740–5000 ms (≈0.2–0.4 wakeups/s each side). Not worth changing.
- qmemman formats debug messages eagerly even at WARNING level (`algo.py:74-76, 221-224, 273-277`):
  47 µs of the 73 µs `algo.balance()` call for 15 domains (lab) — negligible next to xenstore I/O.

---

## Checked, no problem found

- **xenconsoled** (`-i --log=all --timestamp=all --replace-escape`, Qubes patch
  `1004-systemd-enable-xenconsoled-logging-by-default.patch`): `io.c:1392-1399` uses
  `poll(…, -1)` unless a console is rate limited (≥30 events in 200 ms, `io.c:1083-1094,
  1262-1279`). The lab's 13–22 wakeups/s and the constant 86 ms poll timeout come from the lab-only
  `systemd.journald.forward_to_console=1 …max_level_console=debug` kernelopts (pb-desk-1 wrote
  87 KB and sys-whonix 60 KB of console log in 30 s). Default installs: event-driven.
- **xenstored** (C xenstored): `poll` without timeout (LAB-LIVE sampling); 0.45–1.0 wakeups/s in
  quiet windows, all client-driven (qmemman rebalances: 2N reads + up to 2N writes each; meminfo
  writers; vchan setup per qrexec call).
- **virtxend idle**: 0.6 wakeups/s (keepalive). All bursts are Admin-API driven (item 3/4).
  Default config (no overrides in `virtxend.conf`/`libxl.conf`), one client (qubesd).
- **qrexec-policy-daemon**: 0 wakeups/s idle. Per qrexec call (LAB-LIVE, `tools/policy_bench.py`):
  `internal.GetSystemInfo` round trip 1.10 ms (10.4 KB JSON for 30 qubes) + parse 0.09 ms +
  `evaluate()` 0.013–0.093 ms; policy re-parse (97 rules) 20 ms only after an inotify change
  (`qrexec/policy/utils.py:27-126`). qubesd caches system info (`api/internal.py:36-160`). A
  cross-call cache in the daemon is *not* recommended (stale-decision risk for ~1 ms gain). Note:
  the daemon's `qubesd_call()` is a blocking socket call inside its event loop
  (`qrexec/utils.py:86-120`), so it inherits qubesd stalls (item 7).
- **qubes.xml saving**: no periodic saves (no timers in qubesd); saves happen on writes
  (property/feature/tag set, `qubes.FeaturesRequest` at qube start, `qubes.NotifyUpdates`).
  Cost per save: full `__xml__()` + lxml serialization (0.35 ms for 79 KB/30 qubes, lab) + fsync of
  file and directory (`utils.py:225-265`). Acceptable.
- **qubesd idle**: only the Stats tick (item 8) and libvirt keepalive; 0.55 wakeups/s in the
  quietest window. No busy loops found (`grep` for timers/sleeps in `qubes/`).
- **Admin API transport**: dom0 tools talk to `qubesd.sock` directly (no qrexec, no policy);
  qube-originated calls use qrexec socket services (`/etc/qubes-rpc/admin.* -> qubesd.sock`), no
  fork/exec per call. Bulk `admin.vm.property.GetAll` exists and is used by `qvm-ls`/`qvm-prefs`;
  no bulk call for features or volumes (see item 4).
- **LVM per operation** (not idle): every LVM volume start/stop/create/remove ends with
  `reset_cache_coro()` = one async `lvs` run (`storage/lvm.py:512-835`), i.e. about 3 `lvs` runs
  (40 ms each in the lab) per qube start and per stop. Non-blocking (async); batching them is a
  VM-lifecycle latency question for that area, not an idle cost.
- **qmemman logging**: default `log-level = 30` (`/etc/qubes/qmemman.conf`) → 0 journal lines per
  normal rebalance (lab: 368 WARNING lines in 24 h, all "still holds more memory than assigned"
  during other reviewers' qube starts).
- **dom0 meminfo-writer** (accounted, code reviewed by another area): `meminfo-writer 30000 100000`
  = 10.0–10.2 wakeups/s (LAB-LIVE), the largest periodic dom0 waker of this stack in a default
  install; writes only on >30 MB change.

## Lab-baseline leads, verified

| lead (baseline 00:10) | quiet-window measurement | explanation |
|------|--------------------------|-------------|
| qubesd 10.7 wakeups/s | 0.55–5.5/s | baseline was taken while the profiler ran `qvm-run` into 4 qubes (Admin API + qrexec); idle = 3 s Stats tick + keepalive + qui-disk-space every 120 s |
| virtxend 41 wakeups/s, 0.17 % | 0.6/s idle (keepalive); 14.6/s in a window with a qui-disk-space refresh | each `qvm-run` = `admin.vm.List` (~6 RPCs per running qube on R4.3, 326 virtxend context switches) + `CurrentState`; item 3 |
| xenconsoled 16/s | 13–22/s | lab-only console forwarding + rate limiter; default is event-driven |
| xenstored 4.9/s | 0.45–1.0/s | client-driven; qrexec vchan setup + qmemman rebalances during the baseline |

## Artifacts (all under `aws:/srv/qubes-lab/runs/perf-broad-20261208/dom0-mgmt/`)

- `patches/qubes-core-admin-main/0001-0003` (main) and
  `patches/qubes-core-admin-release4.3/0001-0004` (R4.3: power-state fix + the same 3 qmemman
  patches, all apply cleanly).
- `work/tests/`: `test_qmemman_noop.py` (3 tests), `test_qmemmand_idle.py`,
  `test_r43_power_state.py` (7 cases), `model_fanout.py` (MODEL), `rh-meminfo-seq.txt`.
  Run (main): `cd work && PYTHONPATH=$PWD/stub:$PWD/qubes-core-admin python3 -m pytest
  tests/test_qmemman_noop.py tests/test_qmemmand_idle.py`; (R4.3): same with
  `$PWD/qubes-core-admin-r43` and also `tests/test_r43_power_state.py`. Results: main pre-fix
  3 failed / 1 passed, post-fix 4 passed; R4.3 pre-fix 8 failed / 3 passed, post-fix 11 passed.
  `work/stub/` only stubs the `xen.lowlevel` bindings.
- `tools/`: read-only lab probes (`threads.py` per-thread wakeups + blocking-syscall/timeout
  sampler, `qmm_dryrun.py`, `apicount.py`, `apitime.py`, `burst.py`, `stats_sub.py`,
  `policy_bench.py`, `diskspace_count.py`).
- `evidence/`: REAL-HW traces (`rh-target-watch.txt` 120 s, `rh-t2.txt` 60 s, `rh-5min.txt` +
  `rh-5min.summary` 300 s, collector `rh5.sh`) and LAB-LIVE `xenstore-watch /local/domain` traces
  (`lab-xenstore-watch-60s-1.txt`: during other reviewers' qube starts; `-2.txt`: the idle window
  used in item 2).

Not done / limits: no live pre/post deployment of any patch (would need a qubesd/qmemmand
restart in the shared lab); REAL-HW evidence comes from one busy qube only; no Fable/Gemini
adversarial review was run by this subagent.
