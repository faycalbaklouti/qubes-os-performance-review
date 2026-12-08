# Adversarial verification of `notes/dom0-desktop.md` (verifier: fable, 2026-12-08)

Scope: every finding in `dom0-desktop.md`, the two prototype patches, the A/B harnesses and traces.
Method: source reading at the commits in `upstream-commits.txt`, the installed 4.3 copies under
`dom0-desktop/installed/`, GitHub API (branches, PRs, issues), and cheap live re-runs in the lab dom0.
My scripts and raw outputs: `verify-dom0-desktop-fable/` (`t_list.py`, `t_mic.sh`, `t_mic.out`,
`t_glib.py`, `t_guiopts.py`, `t_pool.py`, `t_warn.py`).

Everything measured here is **lab only** (nested Xen-in-KVM, shared and busy). No real-hardware dom0
was available to me either. Evidence tiers I use: LIVE (lab dom0), MODEL (standalone model, no qubesd),
SOURCE (code reading), ARITH (re-computed from the report's own evidence files).

## Verdict table

| # | Finding | Verdict | Main reason |
|---|---|---|---|
| 1 | qui-disk-space rescans all qubes every 120 s; qube list frozen at login; patch | **CONFIRMED-WITH-CORRECTIONS** | Bug and call counts confirmed live. The patch does not fix the long freezes or the `lvs`, and an existing "timer dies on any exception" bug was missed |
| 2 | Login/reconnect storm ~1,600 calls | **CONFIRMED-WITH-CORRECTIONS** | Login sum is right as a sum of single-widget runs. "Every reconnect costs ~1,600" is wrong (about 161 plus lazy re-reads) |
| 2-B1 | qui-domains storage reads for hidden rows | **CONFIRMED** | Source and arithmetic agree |
| 2-B2 | power state from `admin.vm.List` | **CONFIRMED-WITH-CORRECTIONS** | Works (27 -> 0 calls re-run). Must only fill empty caches, not overwrite event-maintained ones |
| 2-B3 | qui-devices skips halted qubes | **CONFIRMED-WITH-CORRECTIONS** (security-relevant) | "A halted qube has nothing attached" is **false for the microphone** (live trace). Patch widens a known startup race; upstream issue #11303 / PR #357 not cited |
| 2-B4 | app menu `menu-favorites` per `.desktop` | **CONFIRMED** | Source. Backporting `faea641` is not a minimal fix |
| 3 | qvm-start-daemon 34 calls per start, "list then get" idea | **DOWNGRADED** | 33 calls, not 34; 30 on the path. Option reads are 18 ms of a 31 s lab start. Only about 36 ms of the "83 ms `lvs` gap" is `lvs`. No patch or test exists |
| 4 | Qube Manager re-reads disk usage per power event | **CONFIRMED** (not re-measured) | Source and arithmetic agree. The fix must keep the "outdated" check |
| 5 | 277 MB PSS for 10 helpers | **CONFIRMED** (lab) | Re-measured 285 MB. The ~100 MB saving is an unverified estimate |
| 6 | 7 qubesd subscriptions | **CONFIRMED** by source | Not re-counted live. Low impact, as the report says |
| 7a-d | small items | **CONFIRMED** | See below |
| 7e | Stats stream while hidden | **UNVERIFIED by me** | Cross-area, not re-checked |

## Answers to the four points I was asked to check

### (1) Can the caching / event-driven changes show stale or wrong security-relevant state?

**qui-disk-space patch: no new stale disk-full state found.**
- Disk numbers are never cached. `Volume.size`/`.usage` always force `admin.vm.volume.Info`
  (`qubesadmin/storage.py:90-102,154-171`) and `Pool.usage_details` always calls qubesd (`:376-392`).
  Only "which qubes exist" and "which are running" come from the event cache.
- Created/removed qubes: LIVE (`t_list.py`): the dispatcher client saw a new qube and dropped a removed
  one; the cache-off client did not see the new one.
- Reconnect: `connection-established` clears every cache (`events/__init__.py:285-288`,
  `app.py:885-910`), and qubesd registers its handlers before sending it
  (`qubes/api/admin.py:1365-1376`), so events lost during a restart cannot leave a stale state behind.
  While qubesd is down the cached "running" value is served, but every disk call fails anyway.
- Warning path equality: the report's A/B check was **vacuous** (no warnings, no problematic qubes in
  the lab). I lowered both thresholds to 2 % in both modules (assisted comparison, `t_warn.py`):
  `pool warnings A: 3 B: 3 equal: True`, `problematic qubes A: 3 B: 3 equal: True
  ['pb-gui-1', 'sys-net', 'sys-whonix']`. `PoolWrapper` values back to back (`t_pool.py`): equal for
  all 3 pools, 3 rounds.
- The pool list stays frozen (#8703); the patch does not change that.

**Missed existing bug that affects disk-full warnings (today and with the patch).**
An exception inside the 120-s callback removes the timer for good. LIVE (`t_glib.py`, PyGObject 3.48.2):
`callback invocations in 1.5 s at 100 ms interval: 1`. SOURCE: a tick while qubesd is unreachable
raises `QubesDaemonCommunicationError` (`app.py:968-973`), which `PoolWrapper._get_attribute`
(`disk_space.py:183-188`, catches only `StoragePoolException`) and `PoolUsageData`
(`:203-206`, only `QubesDaemonAccessError`) do not catch. So one tick during a qubesd restart silently
ends disk-space warnings until the widget restarts. The report's sentence "Warnings are still computed
every 120 s" is only as true as it is today. I did not stop qubesd to show this end to end, so the
propagation part is SOURCE only. Suggested addition to the patch: wrap the tick in `try/except` and
return `True`.

**B2 (power state from the List reply): safe only in the "fill empty cache" form.**
- Same source of truth: `admin.vm.List` and `admin.vm.CurrentState` both call `vm.get_power_state()`
  (`qubes/api/admin.py:160-161`, `:2693`). The call is synchronous, so later events are applied after
  it and win. LIVE re-run of `b2_ab.py`: `CurrentState: 27 -> 0`, `mismatches=[]`.
- Correction: `b2_ab.py` overwrites the cache of **every** object on **every** re-list. Re-lists also
  happen on any `domain-add`/`domain-delete` (`events/__init__.py:270-273`). In those cases the
  event-maintained value ("Transient" after `domain-pre-start`, "Halting" after `domain-pre-shutdown`,
  `app.py:855-876`) would be replaced by qubesd's view, which is "Halted" until the libvirt domain
  exists and "Running" during a shutdown. A starting qube could then read as not running for the rest
  of its boot whenever another qube is created or removed. Fix: set the value only where
  `_power_state_cache is None`. SOURCE only; "0 mismatches" was measured on a quiet system and says
  nothing about transitions.
- Not a security boundary; same model qubesadmin already uses for new objects (`app.py:140-146`).
  Open upstream PR core-admin-client#445 ("Refactor VMCollection") touches the same code.

**B3 (qui-devices skips halted qubes): the central safety claim is wrong for the microphone.**
- The report says a halted qube "cannot expose or hold an attached device" and that qubesd's handlers
  require a running qube. True for block (`qubes/ext/block.py:411,446`) and usb
  (`core3ext.py:634,682`). **False for mic**: `device-list-attached:mic`
  (`qubes-gui-daemon qubesguidaemon/mic.py:102-119`; installed 4.3.18 `:94-110`) checks only that the
  AudioVM is running and reads dom0's `/audio-input-config/<name>`. On shutdown only the
  `device-detach:mic` event is fired (`:337-344`); the key is not reset.
- LIVE, natural path (`t_mic.sh`, throwaway `pb-verify-1`, mic attached, clean shutdown):
  ```
  start rc=0 in 51 s; state=Running
  attach rc=0
  running: key=1 Attached=b"dom0+mic:dom0:mic::m000000 ... frontend_domain='pb-verify-1'\n"
  shutdown rc=0 in 130 s
  after shutdown: state=Halted key=1 Attached=b"dom0+mic:dom0:mic::m000000 ... frontend_domain='pb-verify-1'\n"
  ```
  The report's "132/132 empty" result only reflects that no mic had been attached in the lab.
- Effect on the patch: a widget started in that state shows "mic attached to <halted qube>" today and
  shows nothing with the patch. So "identical device, attachment and assignment state" does not hold
  in general. The patched display is arguably the more accurate one, because the key is removed when
  the qube next starts (`mic.py:286-291`, SOURCE only, not tested live) and `vm_start` re-lists
  attachments (`device_widget.py:665-686`). This needs an explicit decision upstream, not a claim of
  equivalence. The qubesd behaviour itself (mic reported attached to a halted qube) is a small upstream
  bug; **no security impact demonstrated**.
- Startup race: the patch decides from the power state in the `admin.vm.List` reply fetched at the
  start of `initialize_vm_data`. Today each qube is asked directly, later. A qube that finishes
  starting in between, before the events connection exists, is skipped, and qui-devices has no
  `connection-established` handler to recover. This is the same staleness `is_attachable` already has
  (`backend.py:91-100`) and it is already reported upstream: **qubes-issues#11303** with open PR
  **desktop-linux-manager#357** ("devices: reload state when the events connection opens",
  2026-11-27). The report presents the reconnect handler as its own recommendation and does not cite
  them. B3 should be stacked on #357. #357 also re-runs `initialize_dev_data` on every connection, so
  B3's saving would then apply twice at login.
- The patch only touches `initialize_dev_data`. After init nothing changes, including the existing
  weakness that attach/detach events lost during a qubesd restart are never recovered.
- Auto-attach to halted qubes: `Assigned` is still read for every qube; on start `vm_start` re-lists
  and `device-attach` events follow. Unchanged.
- Small: `_may_have_devices` says "unknown state: query as before", but `get_power_state()` swallows
  daemon errors and returns "NA" (`vm/__init__.py:236-240`), which skips the qube.

### (2) The qui-disk-space "qube list frozen at login" bug: CONFIRMED live

`t_list.py`: `A cache-off long-lived client sees new qube: False | list size before/after: 31 31`,
`fresh client sees it: True`, `B dispatcher client sees new qube: True`. Cause as stated
(`app.py:86-90`). ARITH on `trace_idle_269s.txt.gz` (pid 2274380 is qui-disk-space): both ticks are
exactly 42 calls (9 `UsageDetails`, 20 `CurrentState`, 5 `property.Get`, 8 `volume.Info`) while 28-33
qubes existed.

### (3) qvm-start-daemon "list features, then read only existing ones"

- No patch and no test exist. As code this is **unverified**.
- MODEL (`t_guiopts.py`, installed 4.3.36 `retrieve_gui_daemon_options` + `serialize_gui_daemon_options`,
  fake feature stores, fake X display): my implementation of the idea gave **0 mismatches in 20,000**
  random feature sets (6,081 with emitted options, 7,560 where both raise the same error); all 12
  option keys were emitted, including `secure_copy_sequence`, `secure_paste_sequence`,
  `override_redirect_protection`. No-features case: 24 Gets -> 0 Gets + 2 Lists. This is a model of the
  idea, not a test of a fix.
- Pitfall the same test detects: a "truthiness" shortcut differs in **4,502 of 20,000** cases. An
  existing but empty feature means an explicit "false" and must not fall through to the GuiVM default
  (for example `gui-allow-fullscreen=''` on a qube with `gui-default-allow-fullscreen=1`).
- Inheritance: the options use plain `features.get` on the qube, then `gui-default-*` on the GuiVM
  (`qvm_start_daemon.py:213-219`). There is no template inheritance for them, so the qube's own List is
  sufficient. The `CheckWithTemplate` reads (`gui`, `audio`, `rpc-clipboard`, `audio-model`,
  `no-monitor-layout`) must stay as they are.
- A failed or denied List must propagate like a failed Get does today. Treating it as "no features"
  would silently drop the secure copy/paste keys and override-redirect settings. In a GuiVM, policy
  may allow `feature.Get` but not `feature.List`.
- Count corrections (ARITH, `tr_start1.txt.gz`): 33 calls for `pb-desk-1`, not 34; the 34th is
  `CheckWithTemplate+gui ... pb-start-1`, another session's qube at 204775. There are 6
  `CheckWithTemplate`, not 7. Two of the 33 were made at domain-spawn 29.7 s earlier and one after
  `qubes-guid` was exec'd, so 30 are on the domain-start -> guid path.
- The "83 ms gap matched an `lvs`": the `lvm` exec is at 204729.931 and the gap ends at .967, so at
  most 36 ms is `lvs` (matches the 38 ms measured for `lvs` alone). The first 47 ms is qubesd serving
  earlier requests, including qvm-start-daemon's own full `admin.vm.List`.
- Impact: 18 ms of option reads in a 31 s lab start. Low. On `main` there are 13 options (adds
  `max_clipboard_image_size`), and `faea641` already caches the GuiVM half after the first start.

### (4) Lab-only labelling and release4.3 vs main

- `faea641` is handled correctly: release4.3 head of core-admin-client is `57a4b6c` = tag v4.3.36 =
  installed, and the installed `features.py` has no cache. `main` is 4.4.3.
- Inexact: "the lab runs the current release4.3 heads". desktop-linux-manager release4.3 (`abed786`)
  is 8 commits ahead of v4.3.26 (touches `qui/tray/domains.py`, 32 lines, and one line of
  `qui/decorators.py`; `disk_space.py` and `device_widget.py` are unchanged). gui-daemon release4.3 is
  15 commits ahead of v4.3.18. menu, manager, core-admin and core-admin-client are identical to their
  heads.
- `qui-devices-skip-halted.patch` is against `main` only. 4.3.26 has the hard-coded `DEV_TYPES`, so it
  does not apply there as written. On 4.3.26 the harness variant removes 8 calls per halted qube and
  adds 1 failing `webcam.Assigned` call: 147 = 21 x 7 in the report, 119 = 17 x 7 in my re-run
  (433 -> 314 calls). The text "147 Available/Attached calls" is slightly off.
- `qui-disk-space.patch`: `disk_space.py` is byte-identical in main, v4.3.26 and the installed copy;
  `patch --dry-run` applies; the code embedded in `ds_ab.py` equals `proto/disk_space.py`. LIVE re-run:
  64 -> 21 calls per tick with 27 qubes, 10 running (report: 72 -> 23).
- Times are mostly labelled as lab. Three places read stronger than the evidence:
  - The table puts "0.32 -> 0.03 s" next to "freezes 7-22 s". The patch keeps every call synchronous in
    the GTK thread. In the 7.4 s tick, 6.0 s was the wait for the **first** reply while qubesd was
    stalled, and the patched widget would wait just as long.
  - The patch does not remove the per-tick `lvs`. "512 KiB" is specific to the lab volume group.
  - "Login (and every qubesd reconnect) costs ~1,600 calls": only qui-domains, qvm-start-daemon and
    Qube Manager handle `connection-established`. A reconnect costs about 68 + 93 calls plus lazy
    re-reads. The login figure is a sum of single-widget headless runs, not a login trace.
- By the report's own table qui-disk-space uses 0.005 % of a CPU. Finding 1 ranks first as a bug
  fix, not as a performance win.

## Other checks

- All arithmetic I redid is consistent: 9+N+R+2V = 73/72/42; 72 -> 23 = -68 %; ~58,000 calls/day;
  startup sum 1,588; ~650 avoidable; PSS sum 277; idle sums 0.17 % and 6.6 wakeups/s.
- B1: `decorators.py:160-170`, `domains.py:1261-1267` confirmed. Computing on hover puts a synchronous
  qubesd call on the hover path, which can freeze the menu when qubesd stalls; cache it or do it async.
- Finding 4: `qube_manager.py:1272-1285`, `:963-976`, `:1247`, `:286-296` confirmed. 4 of the 8
  `volume.Info` per event are the "outdated" check. A fix must still re-evaluate "outdated" on
  start/shutdown events, or users lose the "restart to get template changes" indicator.
- Finding 5: LIVE re-measure 285 MB PSS for the same 10 processes (app menu 49 MB now).
- 7a: confirmed (a callback returning `None` is removed; same GLib rule as `t_glib.py`). 7c: lab
  `admin.deviceclass.List` = `mic, usb, block, pci`; webcam warnings are in the qubesd journal;
  `5ee6fd9` is in main only.
- Upstream: #8703, #10648, #8442 exist, are open and are described correctly.
- disk-space patch nits: `DiskSpace(qubes_app, dispatcher)` is not kept in a variable (it survives
  through the timer's bound method); no unit test; an exception in the dispatcher task now ends the
  widget (widget-wrapper restarts it), which is the same as the other widgets.

## What I did in the lab (all reverted)

- Created and removed `pb-verify-1` three times (AppVM, 400/1500 MB, no netvm). One start failed
  ("Cannot connect to qrexec agent for 120 seconds"); one start succeeded with `qrexec_timeout=400`,
  mic attached, clean shutdown, removed.
- Wrote and removed one dom0 qubesdb key, `/audio-input-config/pb-verify-1`, to emulate the
  post-shutdown state before I had the natural trace.
- Re-ran `b2_ab.py`, `ds_ab.py`, `b3_ab.py` and three small variants headless as the session user.
  These added webcam "protocol error" warnings to the qubesd journal, as the report's runs did.
- Final check: `qvm-check pb-verify-1` -> non-existent; the qubesdb key is absent. No dom0 file,
  package or service was changed; no existing qube was touched.
