# dom0-desktop — dom0 desktop helpers and GUI tools (Qubes OS 4.3, XFCE session)

Reviewer area: `dom0-desktop`. Scope: qui-domains, qui-devices, qui-updates, qui-disk-space,
qui-clipboard (qubes-desktop-linux-manager), `qubes-app-menu --background`
(qubes-desktop-linux-menu), `qvm-start-daemon --all --watch` (qubes-core-admin-client),
qrexec-policy-agent (qubes-core-qrexec), qubes-device-agent (qubes-desktop-linux-manager
`qui/tools/qubes_device_agent.py`), icon-receiver (qubes-gui-daemon), Qube Manager (qubes-manager),
and the asyncio/GLib glue (python3-gbulb 0.6.6; the lab's PyGObject 3.48.2 has no `gi.events`, so
every widget runs on gbulb).

**Code versions.** Line numbers are for the upstream `main` commits in `upstream-commits.txt`
(desktop-linux-manager `61f1abe`, desktop-linux-menu `621a773`, core-admin-client `9bd168a`,
qubes-manager `d7d1016`, core-admin `73933dd`, gui-daemon `4d8c251`). The lab runs the current
**release4.3** heads: desktop-linux-manager 4.3.26, desktop-linux-menu 1.2.11, python3-qubesadmin
4.3.36, qubes-manager 4.3.25 (checked against the GitHub `release4.3` branches). Where `main`
behaves differently, this report says so. The main difference is that `main` qubesadmin caches
direct feature reads (`faea641`, 2026-10-26). That change is **not** in 4.3.36.

**Lab conditions.** Nested Xen-in-KVM, 4 GB dom0, 20 → 33 qubes (other sessions kept creating
qubes), 4–11 running. The lab was **busy**: other sessions started and stopped qubes every minute
or so. Call **counts** below are exact. Times and CPU % are lab-only indications. I had no access
to a real-hardware dom0, so nothing here is a real-hardware measurement.

**Evidence tiers used.**
- **TRACE**: live lab. A private ftrace instance used a kprobe on `__sys_sendto` that logs every
  Admin API request header (`method+arg dom0 name dest`) with the process name, plus
  `sched_process_exec` events. This is equivalent to strace, which is not installed in dom0.
- **HARNESS**: live lab. The installed widget code was run headless as the session user against
  the live qubesd, with tray icons, notifications and subprocesses stubbed and
  `QubesLocal.qubesd_call` wrapped to count calls.
- **A/B**: the same harness, comparing the installed code with my patched code.
- **PROC**: read-only /proc sampling (schedstat CPU ns, context switches, smaps_rollup).
- **MICRO**: lab microbenchmark.
- **SOURCE**: code reading.

---

## Ranked findings

| # | Component | Finding (plain English) | Evidence | Typical-desktop impact | Fix |
|---|---|---|---|---|---|
| 1 | qui-disk-space | Every 120 s, and on every click, it re-asks qubesd about **every** qube. It runs without the client cache, asks each pool 3 times, makes the calls in the GTK thread, and keeps the **qube list it saw at login forever**. Each tick also makes qubesd run a blocking `lvs`, which reads 512 KiB from disk | TRACE + HARNESS + A/B + PROC | 42–73 calls per tick (9 + N + R + 2·volumes). The widget freezes for 0.3 s (quiet lab) up to 7–22 s (busy qubesd). Qubes created after login never get a disk warning | patch `proto/qui-disk-space.patch`: steady state **72 → 23 calls/tick (−68 %)**, 0.32 → 0.03 s, identical results |
| 2 | all session helpers | Login (and every qubesd reconnect) costs **~1,600 Admin API calls with 33 qubes**, about 40 % of them avoidable. Causes: qui-domains computes disk usage for hidden halted rows; every widget re-fetches each qube's power state one call at a time after `connection-established`; qui-devices lists devices of halted qubes; on 4.3 the app menu reads `menu-favorites` once per `.desktop` file | HARNESS + A/B | Time-to-ready measured alone (lab): qui-devices 1.9 s, qui-domains 1.5 s, app menu 1.3–1.5 s, qvm-start-daemon 0.7 s. At login all of them run at once and compete for qubesd | B1–B4 below. B2 measured 33 → 1 call per widget per reconnect, 0 state mismatches. B3 measured 513 → 366 calls, identical device state |
| 3 | qvm-start-daemon (+ widgets during a start) | Each qube start makes **34 Admin API calls** on the GUI-daemon critical path. 24 of them are `feature.Get` calls for 12 GUI options, mostly unset. Storage reads by other widgets during the start can trigger qubesd's blocking `lvs` and hold up `qubes-guid` | TRACE | Lab: domain-start → qubes-guid exec 173 ms. The option reads took 18 ms; an 83 ms gap matched an `lvs` triggered by qui-domains | look up which features exist with one List call, then Get only those (24 → ~2). Fix the zero-usage re-fetch in qui-domains |
| 4 | Qube Manager (while open) | Re-reads disk usage and the "outdated" flag (8 `volume.Info`) on **every power event** of a running qube. It also loads disk usage of all qubes before it is usable, and polls 8 calls per running qube every 60 s while focused | HARNESS | 305 calls to open (33 qubes), about 40 calls per start/stop cycle, 80 calls/min focused (10 running). Each `volume.Info` can trigger the blocking `lvs` in qubesd | refresh disk usage on the timer only (or only on start/shutdown); load halted qubes' usage after the window is shown |
| 5 | all helpers (memory) | 10 always-on Python/GTK processes use **277 MB PSS** (≈247 MB private) of dom0 RAM. The two prompt agents (≈20 MB each) are idle except while a prompt is shown | PROC | dom0 RAM taken from qubes (dom0 is memory-balanced) | structural: one process for the tray widgets. Estimated ~100 MB PSS saving, not prototyped |
| 6 | event fan-out | 7 persistent qubesd subscriptions (6 × `admin.Events`, 1 × `admin.vm.Stats`, verified with `ss -xp`). Every event is serialized 6 times. qui-clipboard needs 2 events but parses all of them | PROC + MICRO + SOURCE | Low: 1.4 µs dispatch per ignored event plus a wakeup | structural (same as 5). Not worth a minimal patch |
| 7 | small items | (a) qui-domains "refresh storage tooltips every 120 s" runs once and does nothing, so the tooltips never refresh (correctness). (b) A qube with 0 bytes of disk usage is re-queried on every tooltip update. (c) 4.3.26 qui-devices asks qubesd for a `webcam` class that the lab qubesd does not know, which logs a WARNING per qube start (fixed in `main` 5ee6fd9). (d) The app menu checks `internal` twice per qube. (e) The Stats stream stays open while the menu is hidden; this agrees with dom0-mgmt #8, and the client side costs 16–23 µs per qube per tick | TRACE + HARNESS + MICRO | small | one-liners. (a) must **not** be fixed by polling |

Relation to other notes: dom0-mgmt.md #4, #7 and #8 cover the CurrentState cost (~9 libvirt RPCs
per running qube on 4.3), the blocking `lvs` in qubesd, and the Stats stream. This report adds the
widget-side details, the stale-list bug, the UI freezes and a measured prototype. vm-lifecycle.md
F4/F5 document the qubesd freezes during qube start/shutdown that make the widgets' synchronous
calls hang.

---

## Measured baseline

### Idle cost per process (PROC, 300 s, lab busy with other sessions' qube starts)

| process | CPU (% of 1 CPU) | wakeups/s | PSS (MB) | note |
|---|---|---|---|---|
| qui-domains | 0.050 | 1.46 | 28 | 0.33/s are the Stats ticks; the rest is reaction to other sessions' qube events |
| qubes-app-menu --background | 0.046 | 0.70 | 45 | holds the pre-built menu (instant open) |
| qui-clipboard | 0.023 | 0.90 | 27 | receives every event, uses 2 |
| qvm-start-daemon | 0.013 | 1.23 | 22 | guid starts for other sessions' qubes |
| qui-devices | 0.013 | 0.43 | 28 | |
| qui-updates | 0.012 | 0.46 | 26 | |
| icon-receiver | 0.005 | 0.47 | 39 | |
| qui-disk-space | 0.005 | 0.92 | 21 | active only 3 of 300 s; spikes 120 s apart, each with 83–97 context switches (≈ one blocking call each) |
| qrexec-policy-agent | 0.001 | 0.07 | 20 | |
| qubes-device-agent | 0 | 0 | 21 | |
| **sum (10 helpers)** | **≈0.17** | **≈6.6** | **277** | |
| qubesd (reference) | 0.62 | 26.7 | — | includes other sessions' activity |

Truly idle (no qube events), the TRACE shows only two periodic Admin API activities in the whole
session: the qui-disk-space tick (every 120 s) and the Stats stream (every 3 s, qui-domains).
The provided `/tmp/vmprofile-perfbroad.py` (60 s) listed only qui-domains among the helpers
(0.03 %, 0.3 wakeups/s).

### Admin API calls per widget for one throwaway qube (TRACE, installed 4.3 code)

`pb-desk-1`: AppVM, 400/1500 MB, no netvm.

| event | qui-domains | qvm-start-daemon | qui-devices | qubes-app-menu | qui-updates | icon-receiver | others |
|---|---|---|---|---|---|---|---|
| create (`domain-add`) | 13 (9 `volume.Info` for a hidden halted row) | 0 | 0 | 13 (6 × `menu-favorites`) | 5 | 0 | 0 |
| first start | 19 (8 `volume.Info`: usage 0 → re-fetched) | **34** (24 GUI-option `feature.Get`, 7 `CheckWithTemplate`, 2 List, 1 GetAll) | 9 (4 × `device.*.Attached` incl. failing webcam) | 0 | 0 | 2 (List + label, on icon-sender connect) | 0 |
| second start (failed in the overloaded lab) | 5 | 1 | 1 | 1 | 1 | 0 | 0 |
| shutdown | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| remove | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Shutdown and removal are fully event- and cache-driven. A start costs about 64 calls. With
`main`'s feature cache the feature reads drop, but `CheckWithTemplate` is never cached, and a
qube's own missing `gui-*` features are cached only after their first lookup, which never helps
for new disposables.

### Startup cost per widget (HARNESS, 33 qubes, 10–11 running, each widget run alone)

| widget | Admin API calls | time in blocking calls (lab) | largest avoidable part |
|---|---|---|---|
| qui-devices | 529 | 1.86 s | 147 `Available`/`Attached` calls for halted qubes (B3) |
| qui-domains | 310 + 68 after `connection-established` | 0.77 + 0.50 s | 242 storage calls (210 `volume.Info` + 32 `volume.List`) for tooltips, mostly hidden halted rows (B1); 33 `CurrentState` (B2) |
| qubes-app-menu | 363 | 0.39–0.73 s (init 1.3–1.5 s incl. GTK) | 197 `feature.Get menu-favorites`, one per `.desktop` entry (B4); 65 duplicate `CheckWithTemplate internal` |
| qui-updates | 136 | 0.12 s | — (4 features per qube) |
| qvm-start-daemon (`connection-established`) | 93 | 0.66 s | 32 `CurrentState` (B2) |
| qui-disk-space | 89 | 0.47 s | see finding 1 |
| **total** | **≈1,590** | **≈4.8 s** of serialized qubesd time | **≈650 calls (≈40 %)** |

---

## 1. qui-disk-space: a 120-s full re-scan of all qubes, in the GTK thread, with a stale qube list

**Where (main = 4.3.26, identical file):** `qubes-desktop-linux-manager/qui/tray/disk_space.py`
- `:360`: `self.qubes_app = Qubes()` with no `EventsDispatcher`, so the client cache is off.
- `:375`: `GObject.timeout_add_seconds(120, self.refresh_icon)`.
- `:379-381` (tick) and `:442-444` (`make_menu`, on every click): both build `PoolUsageData` and
  `VMUsageData`.
- `:61-70`: `for vm in domains: vm.is_running()`. With the cache off, each call is one
  `admin.vm.CurrentState` (qubesadmin drops `state` from `admin.vm.List`, `app.py:101-105`).
- `:38-51`: `hasattr(vm, "template")` (`property.Get`), then `volumes[n].size` **and**
  `volumes[n].usage`. Each is a separate forced `admin.vm.volume.Info` (`storage.py:90-171`).
- `:164-167`: `PoolWrapper` reads `pool.size`, `pool.usage` and `pool.usage_details`. Each makes
  its own `admin.pool.UsageDetails` (`storage.py:376-427`), so there are 3 identical calls per pool.
- With the cache off, `VMCollection.refresh_cache()` never re-lists after the first time
  (`app.py:86-90`), so the qube list is frozen at widget start.

**Why it wastes resources.** The code is O(all qubes), not O(running qubes), every 2 minutes,
forever. All calls are synchronous in the GTK main loop, so the tray icon and its menu freeze for
the duration. qubesd answers `pool.UsageDetails`/`volume.Info` for the LVM pool through
`refresh_cache()`, which runs a **synchronous** `lvs` when its cache is older than 30 s
(`qubes-core-admin qubes/storage/lvm.py:1007-1010`, `:298-315`). That happens on every tick on an
idle desktop.

**Evidence.**
- TRACE (269 s idle window): exactly **42 calls per tick**, ticks 120 s apart (204274, 204394;
  later 204754, 204994). Each tick: 9 `pool.UsageDetails` (3 pools × 3), 20 `CurrentState`,
  5 `property.Get template`, 8 `volume.Info`. Only **20** qubes are listed although 28–33 existed:
  the frozen list (functional bug, below).
- TRACE: the tick at 204274.02 ended at 204281.40 (**7.4 s**). The first reply took 6.0 s while
  qubesd was busy with another session's qube start (vm-lifecycle F4). The `vm-pool` reply took
  1.23 s while an `lvm` process ran (`lvm` exec at 204280.01).
- HARNESS (33 qubes, 11 running): **72–73 calls per tick**, 0.32–0.37 s of blocking calls in
  quiet moments. The installed widget's first refresh spent **21.7 s** blocked in
  `qubesd_call` when qubesd was stalled.
- PROC: one `lvs` (the exact command qubesd runs) = **4 read I/Os, 512 KiB** from `sda` with
  O_DIRECT (no page cache), ~38 ms; identical over 5 runs.
- A/B (`proto/ds_ab.py`, live): installed 72 calls/tick vs patched **23 calls/tick** (3
  `UsageDetails` + 20 `volume.Info`), 0.32 → **0.03 s**. Pool totals, warnings and the list of
  "problematic" qubes are identical. The first refresh after `connection-established` still
  makes 67 calls (32 `CurrentState`); B2 removes those.

**Typical-desktop impact.** Every 4.3 desktop runs this all day:
~(9 + N + R + 2·V) calls per 2 min (N = qubes, R = running, V = volumes checked). For 40 qubes
and 10 running that is about 80 calls every 2 minutes (~58,000 per day), plus one blocking `lvs`
and 512 KiB of disk reads every 2 minutes. Each `CurrentState` costs ~9 libvirt RPCs per running
qube on 4.3 (dom0-mgmt #3/#4). Clicking the tray icon runs the same scan before the menu appears,
so the click waits 0.3 s in the quiet lab and seconds whenever qubesd is busy (the #10648 class
of hangs).

**Functional bug found on the way.** Qubes created after login are never checked for low disk
space. Removed qubes are skipped through `QubesVMNotFoundError`. Upstream #8703 reports the same
staleness for pools.

**Minimal fix (`dom0-desktop/proto/qui-disk-space.patch`, against main; applies to 4.3.26):**
1. `PoolWrapper`: take `size`/`usage` from the single `usage_details` reply (9 → 3 calls).
2. Create an `EventsDispatcher` and run it on the gbulb/asyncio loop, as qui-updates and
   qui-domains already do. The client cache is then on, the qube list is fresh, and power states
   and properties come from the event-maintained cache. This removes N `CurrentState` and R
   `property.Get` per tick.
3. Optional: one `volume.Info` per volume per refresh (the `_fetch_info(force=False)` idea in
   dom0-mgmt #4) would bring the tick to about 3 + R calls.

**Security argument.** Only a dom0 client changes. It makes the same Admin API methods (fewer of
them) under the same qubesd policy. No qube data is parsed differently, and qubesd is untouched
(invariant 1). The cache is the standard event-invalidated qubesadmin cache that every other
widget already relies on: power state is updated by `domain-*` events and properties by
`property-set/reset` events. Disk-space warnings are not a security boundary. Warnings are still
computed every 120 s, and new qubes are now included (invariant 4 kept, behaviour improved).

**Regression risk.** Low to moderate. The widget switches from `Gtk.main()` to the gbulb loop
(same pattern as the other widgets) and adds one more `admin.Events` subscriber (7 → 8). There is
no unit test for `disk_space.py` today; a test asserting 3 `UsageDetails` per refresh is easy to
add.

**Upstream.** #8703 (open, pools not refreshed) and #10648 (open, GUI hangs while qubesd is
busy). dom0-mgmt #4 proposes a cache-toggle variant (30–56 calls per refresh).

---

## 2. Login and reconnect storm (~1,600 calls with 33 qubes), with four independent small fixes

All widgets start together at login. Each one also re-runs part of its initialization on
`connection-established`, which is the first connection and every reconnect, for example after a
qubesd restart during dom0 updates. They all hit the single-threaded qubesd at the same time as
autostart qubes are starting. Counts are in the startup table above.

### B1. qui-domains computes disk usage for every row, including hidden halted ones, several times
- **Where:** `qui/decorators.py:81-84`. `VMName.__init__` calls 4 `update_*` methods, and each one
  calls `update_tooltip()`. At `:160-170`, `if not self.cur_storage or storage_changed:` runs
  `get_disk_utilization()` (one `volume.Info` per volume) plus `volumes["private"].size` (one
  more `Info`). Then `qui/tray/domains.py:1261-1267` (`initialize_menu`) repeats the fetch with
  `storage_changed=True` for every running qube.
- **Evidence:** HARNESS, qui-domains init: 210 `volume.Info` + 32 `volume.List` out of 310 calls.
  That is 32 rows × 5 plus 10 running × 5. Halted rows are hidden (`update_state` → `hide()`).
- **Fix:** compute the storage line only when the row's tooltip is queried (`query-tooltip`), or
  when the row becomes visible, and cache it for a short time. Test `is None` instead of falsy,
  which also fixes 7b. Saves ~190–242 calls at startup and 5 per created qube.
- **Security:** only the storage numbers in a tooltip change. The template/netvm lines stay
  event-driven exactly as today. **Risk:** low; the first hover on a row costs a few ms.

### B2. Every cache-enabled client re-fetches each qube's power state after `connection-established`
- **Where:** core-admin-client `qubesadmin/app.py:885-910` (`_invalidate_cache_all()` sets
  `_power_state_cache = None` on every existing object) and `:86-120` (`refresh_cache()` keeps
  `state=` from `admin.vm.List`, but uses it only for **new** objects, in `get_blind` at `:140-146`).
  Afterwards, `domains.py:1281-1289` (`refresh_all`) and `qvm_start_daemon.py:934-948` call
  `get_power_state()` once per qube, and each call is an `admin.vm.CurrentState`.
- **Evidence:** HARNESS: 33 `CurrentState` in qui-domains' `refresh_all` and 32 in
  qvm-start-daemon. A/B (`proto/b2_ab.py`, live): **33 calls → 1 call, 0.33 → 0.08 s**, and **0
  mismatches** when each cached state was compared with a direct `CurrentState` for all 32 qubes.
- **Fix (about 3 lines in `refresh_cache`):** when the cache is enabled, set
  `vm._power_state_cache` of each existing object from the `state=` field of the same List reply.
- **Security:** qubesd computes that field with the same `vm.get_power_state()` that
  `CurrentState` returns. The List call is synchronous, so events received meanwhile are
  processed after the cache update and still win. This is the same model qubesadmin already uses
  for newly seen qubes. The widgets show which qube is running, and that display stays as correct
  as today. **Risk:** low; add a unit test in `qubesadmin/tests`. Each removed `CurrentState`
  also saves ~9 libvirt RPCs per running qube on 4.3 (dom0-mgmt #3/#4).

### B3. qui-devices lists devices and attachments of halted qubes
- **Where:** `qui/devices/device_widget.py:369-417`: `Available` (`:379`), `Attached` (`:397`)
  and `Assigned` (`:405`) are called for every qube × every device class.
- **Evidence:** HARNESS: 529 calls. Live check (`halted_dev.py`): for 22 halted qubes,
  **132/132** `Available`/`Attached` calls were empty, as qubesd's handlers require a running qube
  (`qubes/ext/block.py:408-412,444-447`; usb proxy `core3ext.py:631-635,680-683`). A/B
  (`proto/b3_ab.py`): **513 → 366 calls (−29 %), 1.74 → 1.33 s**, with identical device,
  attachment and assignment state and an identical attachable-qube list. The lab has almost no
  devices, so the equality check itself is weak; the argument rests on the qubesd code and the
  132 empty replies.
- **Fix (`proto/qui-devices-skip-halted.patch`):** skip `Available`/`Attached` when the cached
  power state is not running, and keep `Assigned`, which outlives the qube. I also recommend a
  `connection-established` handler that re-lists attachments of running qubes (R × classes calls).
  That closes the race between initialization and subscription that exists already today, and
  covers reconnects.
- **Security:** device attachment display is security-relevant. A halted qube cannot expose or
  hold an attached device. Later changes arrive as `device-*`/`domain-start` events, and
  `vm_start` (`:665-686`) re-lists attachments. With the reconnect handler, the display is at
  least as fresh as today. **Risk:** low.

### B4. App menu: one `feature.Get menu-favorites` per `.desktop` entry (4.3)
- **Where:** desktop-linux-menu `qubes_menu/favorites_page.py:104,146-157` (`_app_info_callback`
  runs for every loaded application and reads the qube's favorites feature each time). In
  addition, `vm_manager.py:56` and `:236` check `internal` twice per qube.
- **Evidence:** HARNESS: 197 `menu-favorites` reads for 33 qubes (≈6 per qube; the count grows
  with the number of apps) and 65 `CheckWithTemplate internal`. TRACE: 6 more for one created qube.
- **Fix:** on 4.3, backport core-admin-client `faea641` (feature cache with event invalidation,
  upstream-reviewed, with tests), which makes the favorites reads 1 per qube. Alternatively,
  memoize per qube within one load pass, invalidated by the page's existing
  `domain-feature-set/delete:menu-favorites` handlers. Pass the `internal` result from
  `load_vm_from_name` to `VMEntry`. **Security:** this affects only the favorites list.
  **Risk:** low.

**Combined:** about 650 of ~1,590 login calls (≈40 %) are avoidable. The same fixes cut qubesd's
work after every qubesd restart.

---

## 3. Qube start critical path: 34 calls in qvm-start-daemon, plus `lvs` stalls caused by widget storage reads

- **Where:** core-admin-client `qubesadmin/tools/qvm_start_daemon.py:203-252`
  (`retrieve_gui_daemon_options`: for each of 12 options, `vm.features.get("gui-X")` at `:215`
  and, if unset, `guivm.features.get("gui-default-X")` at `:218`). It is called from
  `common_guid_args` (`:681`) ← `start_gui_for_vm` (`:741`) ← `on_domain_start` (`:919`).
- **Evidence (TRACE, first start of pb-desk-1):** the domain-start handler made 34 calls before
  and around `exec qubes-guid`. Domain-start to guid exec took **173 ms**. The 24 option reads
  took 18 ms. An **83 ms** gap (204729.884 → .967) matched a qubesd `lvs` (exec at 204729.931).
  That `lvs` was triggered by qui-domains' `volume.Info` for the same qube at 204729.885, re-read
  because the never-started qube's usage was 0 (7b). The vm-lifecycle reviewer separately measured
  1.0–1.35 s qubesd freezes per start.
- **Impact:** about 20–100 ms per qube start in the lab (unverified on hardware). It applies to
  every disposable app launch. Low to medium.
- **Fix:** read the qube's and the GuiVM's feature names once (`features.keys()`, i.e.
  `admin.vm.feature.List`, whose names are cached in `main`) and `Get` only the `gui-*` features
  that exist. That is 24 → about 2 calls on 4.3, and about 12 → 1 for new disposables on `main`.
  Also fix the falsy check in qui-domains (7b) so a start does not trigger storage reads.
- **Security:** GUI daemon options are security-relevant (secure copy/paste sequences,
  override-redirect protection, window limits). The semantics must stay exactly "the qube's own
  `gui-X` if set, else the GuiVM's `gui-default-X` if set, else unset", and the values still go
  through the same validators. A presence check through the List call is equivalent to probing
  with `Get`. Add a unit test showing that `serialize_gui_daemon_options()` output is
  byte-identical for representative feature sets. **Risk:** low to moderate (security-relevant
  configuration; needs that test).

---

## 4. Qube Manager re-reads disk usage on every power event (only while open)

- **Where:** qubes-manager `qubesmanager/qube_manager.py`:
  - `:1272-1285` `on_domain_status_changed` calls `VmInfo.update(update_size_on_disk=True)` for
    pre-start, start, start-failed, stopped, pre-shutdown, shutdown, paused and unpaused. That
    runs `get_disk_utilization()` (`:387`) and `vol.is_outdated()` for every volume (`:294`).
  - For a template, every AppVM based on it also re-runs the outdated check: `update(event="outdated")`
    at `:1276-1279`, which costs `volume.Info` per volume of each running AppVM.
  - `:963-976` timer → `:1247` `update_running_size`: 8 `volume.Info` per running qube every
    60 s while focused, every 300 s otherwise.
  - At load, `VmInfo` computes disk usage for every qube, including halted ones.
  - The same code is in 4.3.25 and `main`.
- **Evidence:** HARNESS: opening costs 305 calls (168 `volume.Info`, 70 `feature.Get`, 33 GetAll,
  33 `volume.List`) and 0.70 s. One power event on a running qube costs 8 `volume.Info`. One
  timer tick costs 80 `volume.Info` with 10 running qubes.
- **Impact:** only while Qube Manager is open: about 40 calls per start/stop cycle and 80 calls
  per minute while focused. Each `volume.Info` can trigger qubesd's blocking `lvs` (at most once
  per 30 s), and it tends to land during qube starts (finding 3).
- **Fix:** on power events, update only fields that depend on power state. Refresh disk usage on
  `domain-start`/`domain-shutdown` at most, or leave it to the existing timer. Load halted qubes'
  usage after the first paint.
- **Security:** only the disk-usage column changes; power-state display is unchanged.
  **Risk:** low.

---

## 5. Memory: 277 MB PSS of dom0 RAM for 10 helpers (structural)

- **Evidence (PROC, smaps_rollup):** qubes-app-menu 45, icon-receiver 39, qui-domains 28,
  qui-devices 28, qui-clipboard 27, qui-updates 26, qvm-start-daemon 22, qui-disk-space 21,
  qubes-device-agent 21, qrexec-policy-agent 20 MB PSS. That is 277 MB PSS, ≈247 MB of it private
  dirty. The 5 `widget-wrapper` bash processes are negligible. After 24 h, RSS showed no growth
  (qui-domains RSS 57 MB, HWM 63 MB). Upstream #8442 reports a long-term leak, with open PRs
  desktop-linux-manager#325 and desktop-linux-menu#75; I did not reproduce it in 24 h.
- **Observation:** each extra Python + GTK + qubesadmin process costs about 20 MB PSS; the two
  prompt agents are close to that baseline and do nothing until a prompt is needed. Running the
  five tray widgets in one process with one qubesadmin app and one dispatcher would save an
  estimated ~100 MB PSS. It would also remove 4 of the 7 qubesd subscriptions (finding 6) and
  share the client cache. This is an estimate and was not prototyped.
- **Security:** all of these are dom0 user-session processes with the same uid and privileges,
  so merging them crosses no trust boundary. Prompts stay separate windows. Availability changes:
  a crash in one widget would take the others down (widget-wrapper restarts them). This is a
  design decision for upstream, not a minimal fix.

## 6. Event fan-out: 7 persistent subscriptions (structural, low)
- **Evidence:** `ss -xp` peers of `/var/run/qubesd.sock`: qui-domains 2, qvm-start-daemon,
  qubes-app-menu, qui-updates, qui-clipboard and qui-devices 1 each. qubesd registers a wildcard
  handler per subscriber on the app and on every qube (`qubes/api/admin.py:1357-1376`) and
  serializes each event for each of them. One (failed) start/stop of pb-desk-1 produced 17 events;
  the busy lab produced about 100 events per minute. Client-side dispatch of an ignored event
  costs 1.4 µs (MICRO) plus a wakeup and parsing. qui-clipboard (`qui/clipboard.py:590`)
  subscribes to everything to watch 2 features.
- **Impact:** low. **Fix:** structural (finding 5) or server-side filtering, which would be an API
  change. Not recommended as a minimal change.

## 7. Small items
- **(a) The qui-domains storage tooltip is never refreshed.** `domains.py:897` registers
  `timeout_add_seconds(120, self.refresh_tooltips)`. `refresh_tooltips` (`:1161-1167`) returns
  `None`, so GLib drops the timer after the first run. It also skips rows that are not
  `is_visible()`, which is all of them while the menu is closed (HARNESS: 0 calls). Storage numbers
  in tooltips are therefore computed when a row is created and never updated (correctness, no
  performance cost today). **Do not fix this by returning `True`:** that would add about 5
  `volume.Info` per running qube every 120 s and more `lvs` runs. Compute on `query-tooltip`
  instead (B1).
- **(b) Zero-usage re-fetch.** `decorators.py:160,166` use `if not self.cur_storage` /
  `if not self.max_storage`, so 0 bytes is treated as "unknown". TRACE: 8–9 extra `volume.Info`
  for a new qube at creation and at its first start. Fix: `is None`.
- **(c) 4.3.26 qui-devices** hard-codes `DEV_TYPES = ["block","usb","mic","webcam"]`. The lab
  qubesd answers `admin.vm.device.webcam.*` with a logged "protocol error" WARNING: one per qube
  start and 2 per qube at widget start (77 such warnings in 50 min of the lab journal).
  Already fixed in `main` by `5ee6fd9` ("Obtain list of device types dynamically"); recommend a
  backport to release4.3.
- **(d) App menu** checks `internal` twice per qube (B4).
- **(e) Stats stream while hidden.** I agree with dom0-mgmt #8. The client side is negligible:
  MICRO, 15.9 µs per running qube per tick (22.7 µs on the `cpu=0` path, which does a style-context
  lookup), i.e. 0.16 ms per tick for 10 qubes. The gain from subscribing only while the menu is
  open is the 0.33 wakeups/s in qubesd and in the widget, plus `main`'s per-tick xenstore reads.
  UX caveat: the first CPU value after opening is 0 %.

---

## Checked, no problem found
- **qrexec-policy-agent / qubes-device-agent:** socket services with no timers. 0–0.07 wakeups/s.
  Icons are cached per prompt. No work while idle. Policy prompts were not touched.
- **gbulb glue:** `call_soon`/`call_later` map to GLib idle/timeout sources (no polling loop).
  The measured idle wakeups of all widgets are near zero apart from the Stats ticks.
- **qui-updates:** a 6-hour timer re-reads 4 features per qube (seen live: 112 calls at the 24 h
  mark). Negligible. No work on qube start/stop.
- **qui-clipboard:** inotify on one file with `ALL_EVENTS` causes a few no-op wakeups per
  copy/paste. Negligible.
- **icon-receiver:** event-driven. Root `SubstructureNotify` wakes it on top-level window
  create/configure (a cheap no-op). Admin API calls happen only when a qube's icon sender
  connects (List + label). Tinting and conversion use numpy.
- **qvm-start-daemon XWatcher:** root `PropertyChange` wakes it on every root property change,
  such as focus changes. Handling is an atom comparison with no Admin API call.
- **App menu open path:** the menu is pre-built in the background; showing it makes no Admin API
  calls. On power changes it re-sorts and re-filters the qube list (cheap at these sizes).
- **qui-domains per event:** only the affected row's submenu is rebuilt. The pause check iterates
  over cached states with no calls. No redraw storms (hidden-menu label updates do not paint).
- **Qube shutdown/removal:** 0 Admin API calls from any widget (TRACE).

## Cross-area notes (for the qubesd / vm-lifecycle reviewers)
- The widget freezes observed here (7.4 s and 21.7 s blocked in `qubesd_call`) coincide with the
  qubesd stalls in vm-lifecycle F4/F5 and the blocking `lvs` in dom0-mgmt #7. A blocked `vm-pool`
  `UsageDetails` waited 1.23 s while another `lvm` process ran. That points to the LVM lock, but
  it is an inference from timestamps.
- `lvs` is not just CPU: each run reads 512 KiB from disk with O_DIRECT (4 I/Os, measured), so the
  qui-disk-space tick is the desktop's only periodic disk I/O source that I found.
- During the start of pb-desk-1, a widget `volume.Info` triggered an 83 ms `lvs` while
  qvm-start-daemon was waiting for qubesd before spawning `qubes-guid`.

## What I did in the lab (all reverted)
- Created throwaway qube `pb-desk-1` (AppVM, label red, memory 400 MB, maxmem 1500 MB, no netvm).
  Started it twice. The second start failed with "Cannot connect to qrexec agent for 120 seconds"
  in the overloaded shared lab. The graceful shutdown took about 8 min because the starved guest's
  zram swapoff was slow. Then `qvm-remove -f`; `qvm-check` confirms it no longer exists.
- Created a private ftrace instance `pbdesk` and kprobe event `pbdesk_sendto` for the duration of
  the measurements, then disabled and removed both. Verified afterwards: `kprobe_events` empty,
  no instances. Before I started, nothing else was using ftrace (`current_tracer` was nop and
  `kprobe_events` was empty).
- The harness, sampler and event-logger scripts were piped into dom0 Python over stdin. No dom0
  file was modified, no package installed, no service or widget restarted. The harness widgets
  ran with stubbed tray icons, notifications and subprocesses, under temporary application IDs.
- Local `/tmp` stayed at 11 %. My local working files were deleted after upload.

## Evidence index (aws:`/srv/qubes-lab/runs/perf-broad-20261208/dom0-desktop/`)
- `evidence/harness_results.txt`: all HARNESS, A/B, MICRO and lvs-I/O outputs, verbatim.
- `evidence/trace_idle_269s.txt.gz`: idle TRACE.
- `evidence/tr_create`, `tr_start1`, `tr_stop1`, `tr_stop1b`, `tr_stop1c`, `tr_cycle2`,
  `tr_remove` (`.txt.gz`): TRACE per lifecycle step, with `PBMARK` markers.
- `evidence/psamp_300s.txt`, `ps_create/start1/stop1.txt`, `vmprofile_60s.txt`: PROC outputs.
- `evidence/ev_cycle2.txt`: admin.Events log.
- `evidence/*.py`, `*.sh`: the exact tools used (`psamp.py`, `harness.py`, `qmh.py`,
  `statsbench.py`, `evlog.py`, `halted_dev.py`, `tsum*.py`, `ftrace_on/off.sh`, `cycle.sh`).
- `proto/qui-disk-space.patch` (+ `disk_space.py`), `proto/qui-devices-skip-halted.patch`
  (+ `device_widget.py`), `proto/ds_ab.py`, `proto/b2_ab.py`, `proto/b3_ab.py`: prototypes and
  A/B harnesses (not committed anywhere; no PRs or issues opened).
- `installed/`: copies of the installed 4.3 Python sources used for the comparisons.
