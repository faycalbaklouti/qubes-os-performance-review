# Implementation report: dom0-desktop (verified fixes)

Topic `dom0-desktop`. Inputs: `notes/dom0-desktop.md` (reviewer), `notes/verify-dom0-desktop-fable.md`,
`notes/verify-dom0-desktop-gemini.md`, `dom0-desktop/proto/`. Briefs: `notes/BRIEF.md`, `notes/IMPL-BRIEF.md`.
The verifiers' corrections are applied as binding (see "Verifier concerns" in each section).

Work tree: `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/dom0-desktop/` (clones, harnesses in
`harness/`, raw outputs in `logs/`). Nothing was pushed and no PR or issue was opened.

## Changelog

**Round 2 (2026-12-08, after the final reviews `notes/verify-impl-maintenance-dom0-desktop-fable.md`
and `...-gemini.md`).** All tests in this round ran under
`systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`.

1. **Rebased** the four desktop-linux-manager commits onto upstream `main` `969aa38` (it was `61f1abe`;
   16 new upstream commits; checked with `git ls-remote`). New hashes: `be7b8c3` -> `9bc9ff0`,
   `9ee965d` -> `cec2e4e`, `771b68a` -> `4d94852`, `4aef464` -> `f5d9bc9`. The three disk-space commits
   applied unchanged. The only conflict was in `qui/tests/test_domains.py` in the fourth commit:
   upstream `ef4e5cf` added `local_name="dom0"` to the same `create()` fixture line and
   `test_local_gui_domain_like_dom0` at the same place. Both sides are kept
   (`create(..., local_name="dom0", halted=())`, both tests). The `decorators.py` change merged
   cleanly; upstream only changed icon sizes there. The rebased commit before step 2 is kept as branch
   `perf/dom0-desktop-rebased-pre-hardening` (`824ce7e`), and the old branch tip as
   `perf/dom0-desktop-before-rebase`.
2. **Fourth commit hardened (the fix-first item).** `on_query_tooltip()` now catches
   `qubesadmin.exc.QubesException`. While qubesd does not answer, the row shows no tooltip (rather
   than a wrong one), a warning without traceback is logged once for that qube, and the next query
   tries again. The used size and the maximum size are now stored together (both or neither), so
   qubesd stopping between the two reads cannot leave half-read numbers (Gemini's note), which
   would have blocked the tooltip for good. New test `test_storage_tooltip_while_qubesd_is_down`
   (qubesd stops after the usage reads, before the private volume size): it fails on the rebased
   commit without this step (no log line, the exception escapes into a printed traceback) and
   passes with it. Mutation check: removing either half of the change makes it fail again
   (`logs/mutation-hardening.log`). One paragraph added to the commit message; the subject is
   unchanged, so the patch file names are the same.
3. **Re-verified:** per-commit pre/post tests on the rebased branch (`logs/prepost-rebased-969aa38.log`);
   `qui` 137 -> 142 passed and the CI command (`qubes_config/tests qui`) 442 -> 447 passed (1 skipped
   each) on `969aa38`; black and pylint unchanged; patches re-exported under the same names; `git am`
   of all five patches onto fresh clones of current upstream `main` (desktop-linux-manager `969aa38`,
   core-admin-client `9bd168a`) succeeds, the resulting trees are identical to the branches, and `qui`
   passes there (142) with core-admin-client `main` with or without fix 3. The core-admin-client commit
   `1e5b4b3` is unchanged (its upstream `main` did not move).
4. **release4.3 re-checked** with the new commits: the three disk-space commits still cherry-pick
   cleanly; the hardened fourth commit now also conflicts in `qui/decorators.py`, but only in context
   (the new logger line sits next to `main`'s icon-size code). Resolved in scratch branch
   `r43-check-dlm`: `91 passed` with core-admin-client 4.3.36 (pristine release4.3: 86).

## Summary

| # | Repo / file | What the commit does (plain English) | Commit (branch `perf/dom0-desktop`) | Test: before -> after | Measured effect |
|---|---|---|---|---|---|
| 1a | desktop-linux-manager `qui/tray/disk_space.py` | **Bug fix.** The disk space widget now notices qubes created after login (including disposables). Before, it listed the qubes once at login and never checked new ones for low disk space. | `9bc9ff0` | new test fails (pre-fix tree has no events dispatcher) -> passes | mock: new qube checked: no -> yes. Calls per 120-s tick 23 -> 18 |
| 1b | same | **Bug fix.** One failed check (for example while qubesd restarts during a dom0 update) no longer stops all later disk space warnings until the widget restarts (usually the next login). | `cec2e4e` | new test fails (`QubesDaemonCommunicationError` escapes the tick) -> passes | real GLib timer, qubesd down, 1 s at 20 ms: 1 tick -> 46 ticks |
| 1c | same | Ask qubesd about each storage pool once per check instead of three times. Disk usage is still read fresh on every check. | `4d94852` | new test fails (3 calls per pool) -> passes | mock: 18 -> 10 calls/tick. **Lab: 54 -> 17 calls/tick** (1a+1c, 23 qubes, 8 running), identical results |
| 2 | desktop-linux-manager `qui/decorators.py` | qui-domains reads a qube's disk usage when its tooltip is first shown, not for every hidden (halted) qube at startup. Tooltip text unchanged. | `f5d9bc9` | new tests fail (storage calls for halted qubes at startup; qubesd-down case) -> pass | mock (30 halted qubes): startup 369 -> 58 calls, 37/37 tooltips identical. **Lab: startup 218 -> 93 calls, 15/15 halted-row tooltips identical** |
| 3 | core-admin-client `qubesadmin/app.py` | After a (re)connection, take each qube's power state from the qube list qubesd already sent, but only where nothing is cached, so event-maintained values such as "Halting" are never overwritten. | `1e5b4b3` | new test 013 fails (extra `admin.vm.CurrentState`) -> passes; test 014 guards against overwriting | **Lab: 23 -> 0 `CurrentState` calls after connection-established, 0 mismatches** |

Exported patches (generated with `git format-patch`, verified with `git am` on a fresh `origin/main`
worktree, the result is identical to the branch):

- `aws:/srv/qubes-lab/runs/perf-broad-20261208/patches/qubes-desktop-linux-manager/dom0-desktop-0001-Disk-space-widget-check-qubes-created-after-it-start.patch`
- `.../qubes-desktop-linux-manager/dom0-desktop-0002-Disk-space-widget-keep-checking-after-a-failed-refre.patch`
- `.../qubes-desktop-linux-manager/dom0-desktop-0003-Disk-space-widget-read-the-usage-of-each-pool-once-p.patch`
- `.../qubes-desktop-linux-manager/dom0-desktop-0004-qui-domains-read-the-disk-usage-of-a-qube-when-its-t.patch`
- `.../qubes-core-admin-client/dom0-desktop-0001-app-take-power-states-from-admin.vm.List-when-none-i.patch`

(The `dom0-desktop-` prefix avoids clashing with other topics' patches in the same directories.)
All commits: author `faycalbaklouti <133955468+faycalbaklouti@users.noreply.github.com>`, trailer
`Co-authored-by: sisyphus-dev-ai <...>`, no `Signed-off-by`, secret regex scan of the patch files clean.

Base commits (current upstream `main`, re-checked with `git ls-remote` in round 2):
desktop-linux-manager `969aa38` (round 1: `61f1abe`), core-admin-client `9bd168a`. Test outputs quoted
below are from `logs/prepost-rebased-969aa38.log` (round 2); lab and harness numbers are from round 1
(the code they measured is unchanged except for the round-2 hardening of the fourth commit).

**Evidence tiers used here.** UNIT = pytest/unittest with the qubesadmin mock app (deterministic).
HARNESS = the same mock app driven by a script, including the real GTK/GLib machinery under Xvfb
(deterministic, not committed). LAB = live nested lab dom0 (Qubes 4.3.2, Xen-in-KVM), read-only,
call counts only; times are lab-only indications. No real-hardware measurement was made.

**Test environment.** AWS host (Ubuntu 24.04): Python 3.12.3, PyGObject 3.48.2, GTK 3.24.41,
pytest 7.4.4, Xvfb; gbulb 0.6.6 (wheel unpacked in `impl/dom0-desktop/pydeps`); desktop-linux-manager
tests run against core-admin-client `main` and core-qrexec `main` as the upstream CI does
(`PYTHONPATH=... xvfb-run pytest`); core-admin-client tests run with the upstream runner
(`python -m unittest discover -s qubesadmin/tests -p '*.py'` under `xvfb-run`, package installed
editable in a venv) and with pytest. Style: black 26.12.0 (`-l88 --check`), pylint 4.1.5 with each
repo's rc file / CI command, mypy (core-admin-client `app.py`).

---

## Fix 1: qui-disk-space (three commits)

### 1a `9bc9ff0` Disk space widget: check qubes created after it started

**Diff** (`qui/tray/disk_space.py` +31/-6, new `qui/tests/test_disk_space.py`): `DiskSpace` takes the
Qubes app and an events dispatcher (`DiskSpace(qubes_app, dispatcher)`, like the other widgets),
`Gtk.main()` is removed from the constructor, and `main()` creates
`qubesadmin.events.EventsDispatcher(qubes_app)` and runs `dispatcher.listen_for_events()` with
`qui.utils.run_asyncio_and_show_errors()` on the gbulb / `GLibEventLoopPolicy` loop (same code as
qui-domains/qui-updates/qui-devices). `main()` keeps `app` alive until the loop ends (`del app`
afterwards, as in `device_widget.py`), which addresses the "app object not kept" remark of both
verifiers on the prototype.

**Why.** Without a dispatcher, qubesadmin lists qubes once and never again
(`VMCollection.refresh_cache()` returns early once initialized), and the cache is off, so every tick
asked every qube for `CurrentState` and every running one for `property.Get template`.

**Test** `test_qube_created_later_is_checked`: qubesd lists `new-qube` (running, 95 % full) only after
the widget started; the test switches the mock `admin.vm.List` reply and delivers `domain-add` through
the widget's dispatcher, then runs a tick. Pre/post (`logs/prepost-rebased-969aa38.log`):

```
### desktop-linux-manager: tests of 9bc9ff0, code of 969aa38 (PRE-FIX)
E       TypeError: DiskSpace.__init__() takes 1 positional argument but 3 were given
FAILED qui/tests/test_disk_space.py::test_qube_created_later_is_checked - Typ...
1 failed, 1 warning in 0.04s
### desktop-linux-manager: tests of 9bc9ff0, code of 9bc9ff0 (POST-FIX)
1 passed, 4 warnings in 0.06s
```

The pre-fix failure is a constructor error, because the unmodified widget has no dispatcher at all.
The behavioural failure of the unmodified widget is shown by the harness `harness/ds_harness.py`, which
drives the untouched upstream class (`DiskSpace()`, `Qubes` pointed at the same mock, `Gtk.main`
stubbed) through the same scenario (HARNESS):

```
tree: .../wt-dlm-upstream/qui/tray/disk_space.py | constructor: upstream
1. new qube checked on next tick: False | warned: [] | admin.vm.List calls in tick: 0 | calls for new-qube: 0
tree: .../qubes-desktop-linux-manager/qui/tray/disk_space.py | constructor: patched
1. new qube checked on next tick: True | warned: ['new-qube'] | admin.vm.List calls in tick: 1 | calls for new-qube: 5
```

(Fable's live `t_list.py` already confirmed the frozen list on the lab: a cache-off client never saw a
new qube, a dispatcher client did.)

### 1b `cec2e4e` Disk space widget: keep checking after a failed refresh

**Diff** (+12/-2): `refresh_icon()` (the 120-s GLib callback, also used for the first check) now calls
the unchanged body, renamed `check_disk_usage()`, inside `try/except Exception`, logs with
`logging.getLogger("qui-disk-space").exception(...)` and always returns `True`.

**Why.** PyGObject removes a timeout source whose callback raises. Verified on the test host
(PyGObject 3.48.2, same as the lab): a raising 10 ms timeout ran once in 0.5 s. A
`QubesDaemonCommunicationError` (qubesd restarting) is not caught by `PoolWrapper`/`PoolUsageData`, so
one bad tick ended all later checks (Fable's finding, SOURCE + GLib model).

**Test** `test_refresh_survives_qubesd_error`: every qubesd call raises
`QubesDaemonCommunicationError`; the tick must return `True` and log it; then qubesd answers again
with a 97 % full pool and the next tick must warn.

```
### desktop-linux-manager: tests of cec2e4e, code of 9bc9ff0 (PRE-FIX)
E       qubesadmin.exc.QubesDaemonCommunicationError: Failed to connect to qubesd service
FAILED qui/tests/test_disk_space.py::test_refresh_survives_qubesd_error - qub...
1 failed, 1 passed, 4 warnings in 0.09s
### desktop-linux-manager: tests of cec2e4e, code of cec2e4e (POST-FIX)
2 passed, 4 warnings in 0.07s
```

HARNESS with the real GLib main loop (the widget's tick registered as a 20 ms GLib timeout, qubesd
down for 1 s): upstream `ticks run in 1 s: 1` (timer gone after the first exception), patched
`ticks run in 1 s: 46`.

### 1c `4d94852` Disk space widget: read the usage of each pool once per refresh

**Diff** (+5/-3): `PoolWrapper` reads `usage_details` once and takes `size = usage_details.get("data_size")`,
`usage = usage_details.get("data_usage")` from that reply. `Pool.size` / `Pool.usage` are exactly
`int(usage_details['data_size'|'data_usage'])` or `None` (`qubesadmin/storage.py`), and the reply
values are already `int`. Error handling is unchanged: an access error makes `getattr()` return the
default (`QubesPropertyAccessError` is an `AttributeError`), so size/usage are `None` as before; a
`StoragePoolException` still sets `has_error`. Nothing is cached between ticks: `Pool.usage_details`
and `Volume.size/usage` always call qubesd.

**Test** `test_refresh_reads_each_pool_once`: one steady-state tick makes exactly one
`admin.pool.UsageDetails` per pool and otherwise only `admin.vm.volume.Info`; then the vm-pool reply is
changed to 97 % and sys-net's private volume to 95 %, and the next tick must warn about both
(freshness, no caching across ticks).

```
### desktop-linux-manager: tests of 4d94852, code of cec2e4e (PRE-FIX)
E       AssertionError: assert ['file', 'fil...-kernel', ...] == ['file', 'lin...m', 'vm-pool']
E         At index 1 diff: 'file' != 'linux-kernel'
E         Left contains 8 more items, first extra item: 'linux-kernel'
E         Use -v to get more diff
FAILED qui/tests/test_disk_space.py::test_refresh_reads_each_pool_once - Asse...
1 failed, 2 passed, 4 warnings in 0.08s
### desktop-linux-manager: tests of 4d94852, code of 4d94852 (POST-FIX)
3 passed, 4 warnings in 0.07s
```

### Measurements for fix 1

| tier | setup | upstream | after 1a+1b | after 1c |
|---|---|---|---|---|
| HARNESS (mock) | MockQubes: 3 qubes (2 running), 4 pools; steady-state tick | **23** calls: 12 UsageDetails, 3 CurrentState, 2 property.Get, 6 volume.Info | 18: 12 UsageDetails, 6 volume.Info | **10**: 4 UsageDetails, 6 volume.Info |
| LAB (read-only, 2026-12-08 02:50 UTC) | 23 qubes, 8 running, 3 pools; installed 4.3.26 widget vs patched file, headless | **54** calls/tick: 9 UsageDetails, 23 CurrentState, 8 property.Get, 14 volume.Info (0.08 s) | — | **17** calls/tick: 3 UsageDetails, 14 volume.Info (0.01 s) |

LAB details (`logs/live-check-lab-20261208T0250Z.out`): the patched widget's first tick after the
events connection came up made 49 calls (23 `CurrentState` + 1 List + 8 GetAll + 17), because the lab's
python3-qubesadmin 4.3.36 does not have fix 3; with fix 3 that tick would drop the 23 `CurrentState`
calls. Results compared at the same moment with both warning levels lowered to 2 % in both modules (so
the lists are not empty, as Fable did for the prototype): pools, pool warnings, total size and the
list of qubes over the level are **IDENTICAL** (`varlibqubes`, `vm-pool` pool warnings plus the vm-pool
metadata warning; qubes `pb-gui-1`, `sys-net`, `sys-whonix`). Times are lab-only indications.

Per tick on a desktop with N qubes, R running, P pools, V checked volumes: upstream `3P + N + R + 2V`,
patched `P + 2V` in steady state. The first tick after each (re)connection also re-lists qubes and
reads the properties of running qubes once (and, without fix 3, N `CurrentState`).

### Security argument (fix 1)

- Only a dom0 client changes. It makes a subset of the same read-only Admin API calls under the same
  qrexec/qubesd policy. No qube-controlled data is parsed differently and qubesd is untouched
  (invariant 1). The new `admin.Events` subscription is the same call that six other helpers of the
  same session already make (qui-domains, qui-devices, qui-updates, qui-clipboard, the app menu and
  qvm-start-daemon).
- Disk usage numbers are never cached: pool and volume usage are read from qubesd on every tick
  (tested). Only "which qubes exist" and "which are running" come from the standard event-maintained
  qubesadmin cache that qui-domains uses to show running qubes.
- Behaviour users rely on (invariant 4) improves: new qubes and disposables are checked, and warnings
  survive qubesd restarts.

### Verifier concerns addressed / remaining

- Fable: "timer dies on any exception" (missed bug) -> fixed by 1b, with a test.
- Fable + Gemini: prototype dropped the reference to the app object -> `main()` keeps `app` until the
  loop ends.
- Fable: the prototype's A/B equality was vacuous -> LAB comparison with lowered thresholds (identical),
  and unit tests that produce real pool and qube warnings.
- Fable: the patch does **not** remove the long freezes or qubesd's `lvs`: calls stay synchronous in the
  GTK thread, and the first pool/volume read after 30 s still makes qubesd run `lvs`. No time
  improvement is claimed beyond the lab indications above.
- Gemini: release4.3 qubesadmin lacks 4 power events (`domain-pre-shutdown`, `domain-shutdown-failed`,
  `domain-suspended`, `domain-resumed`). For this widget that is harmless: it only uses `is_running()`,
  which is `True` for "Running", "Halting" and "Suspended" alike.
- Gemini: reconnect window. Between a qubesd restart and the next `connection-established` (the
  dispatcher retries every `QUBESD_RECONNECT_DELAY` = 1 s), a tick can use the pre-restart qube list and
  power states; disk numbers are still read live, and the next tick (120 s) uses fresh data. Same window
  as every other widget; not a security property. Not changed here.
- The pool list stays frozen for the widget's lifetime (#8703); not changed.

### Regression risks (fix 1)

- The widget now runs on the gbulb/asyncio loop instead of `Gtk.main()`, like the other widgets. If the
  dispatcher task fails, the widget shows the standard error dialog and exits; systemd
  (`qubes-widget@.service`, `Restart=on-failure`) restarts it. Same as the other widgets.
- One more persistent `admin.Events` subscription (7 -> 8): qubesd serializes each event once more, and
  the widget wakes up for every event (the reviewer measured 1.4 µs of client dispatch per ignored
  event, MICRO).
- 1b catches every exception: a programming error would be logged every 120 s instead of ending the
  widget. If qubesd is not reachable when the widget starts, the widget keeps running and retries
  instead of exiting; its tray icon stays empty until the first successful check (cosmetic).

### release4.3

`disk_space.py` is byte-identical in `main`, v4.3.26 and the lab's installed copy (sha256
`44430821...`). All three commits cherry-pick cleanly onto `origin/release4.3` (`abed786`). With
core-admin-client release4.3 (v4.3.36) the `qui` tests on release4.3 + the 4 commits pass:
`91 passed` in round 2 (`90` in round 1; pristine release4.3: `86 passed`). The harness gives the same numbers on that tree
(23 -> 10 calls/tick, new qube checked, 47 ticks with qubesd down).

---

## Fix 2: qui-domains reads disk usage when the tooltip is shown (finding 2.B1)

### `f5d9bc9` qui-domains: read the disk usage of a qube when its tooltip is shown

**Diff** (`qui/decorators.py` +33/-6, round 2 included):
- `VMName.__init__`: for a qube that is not an AdminVM, `label.set_has_tooltip(True)` and connect
  `query-tooltip` to the new `on_query_tooltip()`.
- `update_tooltip()`: the storage numbers are read only when `storage_changed=True`, into local
  variables, and then stored together (`self.cur_storage, self.max_storage = ...`), so they are either
  both set or both still `None`. If they were never read, it updates the template/netvm fields as
  before and returns without setting the markup.
- `on_query_tooltip()`: if the numbers were never read, call `update_tooltip(storage_changed=True)`
  (which sets the markup), then return `False` so GTK's default handler shows the markup. If that
  raises `qubesadmin.exc.QubesException` (qubesd restarting or not answering), no markup is set, so
  no tooltip is shown; one warning without traceback is logged per qube
  (`Cannot read the disk usage of <qube>: <error>`, logger `qui-domains`), and the next query, which
  GTK sends on pointer motion, tries again. An access-denied `volume.Info` is still handled inside
  `update_tooltip()` as upstream does (shown as `0.00GB`).
- Unchanged: qubes running at widget start still get the numbers right away
  (`initialize_menu()` calls `update_tooltip(storage_changed=True)`); the 120-s `refresh_tooltips`
  one-shot timer (7a) is untouched and not turned into polling; the tooltip format and translatable
  strings are unchanged. A qube with 0 bytes used is no longer re-read on every tooltip update (7b),
  because "not read yet" is now `None`, not "falsy".

**Test** `test_storage_read_when_tooltip_shown` (in the existing `qui/tests/test_domains.py` fixture,
with two extra halted qubes): no `admin.vm.volume.*` call for halted qubes at startup; then `work`
starts, `query-tooltip` is emitted twice on its label through GTK, the markup must be exactly
`<b>work</b>\nTemplate: <b>fedora-36</b>\nNetworking: <b>sys-firewall</b>\nPrivate storage: <b>0.75GB/1.00GB (75.0%)</b>`,
and the numbers must be read once (1 `volume.List` + 5 `volume.Info`), not on every query.

**Test** `test_storage_tooltip_while_qubesd_is_down` (round 2): `work` starts; qubesd then answers
the usage reads (1 `volume.List` + 4 `volume.Info`) and stops before the private volume size is read,
the worst moment for a half-filled state. Three queries: the label must have no tooltip markup,
exactly one log record `Cannot read the disk usage of work: Failed to connect to qubesd`, and no
`Traceback` on stderr. qubesd answers again: the next query must show exactly the normal tooltip.

Pre/post on the rebased branch, against upstream's `decorators.py` and against the rebased commit
without the round-2 hardening (`824ce7e`):

```
### desktop-linux-manager: tests of f5d9bc9, code of 4d94852 (PRE-FIX)
E       AssertionError: assert not [('personal', 'admin.vm.volume.List', None, None), ('personal', 'admin.vm.volume.Info', 'root', None), ...
E       AssertionError: assert '<b>work</b>\nTemplate: <b>fedora-36</b>\nNetworking: <b>sys-firewall</b>\nPrivate storage: <b>0.75GB/1.00GB (75.0%)</b>' is None
FAILED qui/tests/test_domains.py::test_storage_read_when_tooltip_shown - Asse...
FAILED qui/tests/test_domains.py::test_storage_tooltip_while_qubesd_is_down
2 failed, 16 passed, 5 warnings in 0.26s
### desktop-linux-manager: tests of f5d9bc9, code of f5d9bc9 (POST-FIX)
18 passed, 5 warnings in 0.24s
### desktop-linux-manager: tests of f5d9bc9, code of 824ce7e (PRE-FIX)
E       AssertionError: assert [] == ['Cannot read...ct to qubesd']
E         Right contains one more item: 'Cannot read the disk usage of work: Failed to connect to qubesd'
E         Use -v to get more diff
FAILED qui/tests/test_domains.py::test_storage_tooltip_while_qubesd_is_down
1 failed, 17 passed, 5 warnings in 0.28s
### desktop-linux-manager: tests of f5d9bc9, code of f5d9bc9 (POST-FIX)
18 passed, 5 warnings in 0.24s
```

(Upstream fails the qubesd-down test differently: it reads the numbers when the row is created, so a
tooltip is already set; that is the startup cost fixed by this commit, not a wrong display.)
Mutation check (`harness/mutants.sh`, `logs/mutation-hardening.log`): with only the `try/except`
(numbers stored one by one) the test fails because the tooltip never recovers after qubesd is back
(`assert False where False = query_tooltip(...)`); with only the "both or neither" storing it fails
because the error escapes (`assert [] == ['Cannot read...']`).

### Measurements (fix 2)

| tier | setup | upstream | patched |
|---|---|---|---|
| HARNESS (mock, `harness/b1_compare.py 30`) | 37 rows: 30 halted AppVMs (usage 0 / 25 / 50 %), 2 running, a StandaloneVM, a TemplateVM, a qube whose `volume.Info` is denied, dom0 | startup **369** calls, 323 storage calls (287 `volume.Info` + 36 `volume.List`) | startup **58** calls, 12 storage calls (the 2 running qubes) |
| same | after starting every halted qube and querying every row's tooltip 3 times | 0 more calls | 201 calls (about 6 per row, once; 0 on later queries) |
| same | displayed tooltip of all 37 rows | | **byte-identical** (`cmp` of the two JSON dumps) |
| HARNESS (real GTK tooltip machinery: row label in a window under Xvfb, pointer moved onto it with XTest, `harness/b1_hover.py`) | halted qube `work` | 6 storage calls at row creation; tooltip shown | 0 at creation, 6 on first hover; tooltip window shown with the same markup; 3 `query-tooltip` emissions in 3 s (no re-query loop); dom0 row 5 emissions in both |
| LAB (read-only, installed 4.3.26 `decorators.py` vs the same file with this change applied in memory) | 23 qubes, 8 running, 15 halted rows | startup **218** calls (167 storage) | startup **93** calls (42 storage); querying the 15 halted rows: 90 calls; **15/15 tooltips identical** |

On release4.3 (core-admin-client 4.3.36) the mock harness gives 269 -> 58 startup calls and identical
tooltips.

### Security argument (fix 2)

Only when the storage numbers in a tooltip are read changes; the same read-only `admin.vm.volume.*`
calls are made, later and fewer. The template, networking and "outdated"/"updates available" lines and
icons stay event-driven exactly as before. No qube-controlled data is parsed differently and qubesd is
unchanged (invariant 1). Disk usage in a tooltip is not a security indicator.

### Verifier concerns addressed / remaining

- Fable: "computing on hover puts a synchronous qubesd call on the hover path ... cache it or do it
  async". The value is read once per row and kept (as before), and qubes running at widget start are
  still read at startup. Remaining: the first hover over a qube that was halted at widget start makes
  about 6 synchronous calls; if qubesd is stalled at that moment, that tooltip (not the widget) waits.
  Not made asynchronous: qubesadmin objects are not thread-safe, and the calls are the same kind the
  widget already makes synchronously in its event handlers.
- Both verifiers: do not fix 7a by polling. Not touched.
- This also removes the widget's storage reads at a qube's creation and first start, which the reviewer
  saw coincide with qubesd `lvs` runs during qube starts (finding 3, about 36 ms of `lvs` per Fable).
- Final review, Fable correction 2 (round 2): `on_query_tooltip()` caught nothing, so with qubesd down
  every query printed a traceback. Now caught, logged once per qube, no tooltip shown, retried on the
  next query.
- Final review, Gemini note (round 2): qubesd stopping between the two reads could leave `cur_storage`
  set and `max_storage` `None` (a later `TypeError`, and the tooltip never read again). Both are now
  stored together; covered by the new test and the mutation check.

### Regression risks (fix 2)

- Before its first hover, the label of a qube that was halted at widget start has no tooltip text, so an
  accessibility tool reading the tooltip as the description sees nothing until then (the row itself is
  hidden while the qube is halted). Showing a tooltip without the storage line until then would need a
  new translatable string; not done.
- Setting the tooltip markup inside `query-tooltip` makes GTK query once more (measured: one extra
  emission, then stable; no loop). For dom0 (AdminVM) no handler is connected, since its tooltip never
  has storage numbers.
- While qubesd does not answer, each query of a never-read row makes one failed qubesd call (a refused
  connection; no traceback, one log line per qube). If qubesd is stalled rather than down, that first
  hover waits, as noted above.

### release4.3

Round 2 (hardened commit `f5d9bc9`): it conflicts on release4.3 in both files, in context only:
in `qui/decorators.py` the new logger line sits next to `main`'s icon-size code, and in
`qui/tests/test_domains.py` `main` has extra tests and the `local_name` fixture argument. Resolved in
scratch branch `r43-check-dlm` (keep the release4.3 side plus the new lines): release4.3 + 4 commits
`91 passed` with core-admin-client 4.3.36 (pristine release4.3: 86). The lab's installed 4.3.26
`decorators.py` differs from both branches; the round-1 storage hunks applied to it unchanged (LAB
row above). (Round 1: the unhardened commit conflicted only in the test file; 90 passed.)

---

## Fix 3: core-admin-client fills empty power-state caches from `admin.vm.List` (finding 2.B2)

### `1e5b4b3` app: take power states from admin.vm.List when none is cached

**Diff** (`qubesadmin/app.py` +12): at the end of `VMCollection.refresh_cache()`, when the cache is
enabled, for each existing VM object **whose `_power_state_cache is None`**, set it from the `state=`
field of the same `admin.vm.List` reply (as `get_blind()` already does for objects created from the
list). Existing cached values are never overwritten.

**Why.** `connection-established` (first connection and every qubesd restart) clears all caches;
qui-domains `refresh_all()` and qvm-start-daemon `on_connection_established()` then call
`get_power_state()` for every qube, one `admin.vm.CurrentState` each.

**Tests** (`qubesadmin/tests/app.py`):
- `test_013_refresh_fills_power_state_cache`: after `connection-established`, iterating the qubes and
  reading every power state makes only the `admin.vm.List` call (the mock raises on any unexpected
  `CurrentState`), and the objects are the same instances.
- `test_014_refresh_keeps_cached_power_state`: `vm1` gets `domain-pre-shutdown` ("Halting"); another
  qube is added while qubesd still lists `vm1` as `Running`; after the re-list `vm1` must still be
  "Halting" (the race both verifiers found in the prototype).

```
### core-admin-client: tests of 1e5b4b3, code of 9bd168a (PRE-FIX)
E           AssertionError: Unexpected call ('vm1', 'admin.vm.CurrentState', None, None)
PASSED qubesadmin/tests/app.py::TC_00_VMCollection::test_014_refresh_keeps_cached_power_state
FAILED qubesadmin/tests/app.py::TC_00_VMCollection::test_013_refresh_fills_power_state_cache
1 failed, 1 passed, 66 deselected in 0.10s
### core-admin-client: tests of 1e5b4b3, code of 1e5b4b3 (POST-FIX)
PASSED qubesadmin/tests/app.py::TC_00_VMCollection::test_013_refresh_fills_power_state_cache
PASSED qubesadmin/tests/app.py::TC_00_VMCollection::test_014_refresh_keeps_cached_power_state
2 passed, 66 deselected in 0.07s
```

Test 014 passes before the fix by design (it guards the "fill only empty" rule). Mutation check: with
the prototype's unconditional overwrite (`b2_ab.py` behaviour) in a scratch worktree, test 014 fails
(`'Running' != 'Halting'`) and so does the existing `test_050_automatic_reset_cache`
(`'Halted' != 'Running'`).

**LAB** (read-only, python3-qubesadmin 4.3.36 with the same fill-only-empty logic applied in memory,
adapted to 4.3.36's `_vm_list`; 23 qubes): after `_invalidate_cache_all()` (what
`connection-established` does), reading every qube's power state:
`installed: {'admin.vm.CurrentState': 23, 'admin.vm.List': 1} 0.068 s, mismatches=[]` ->
`fill-only-empty: {'admin.vm.List': 1} 0.015 s, mismatches=[]` (mismatches = differences from a direct
`CurrentState` for every qube right after; lab times are indications only).

### Security argument (fix 3)

qubesd fills `state=` in `admin.vm.List` and the `admin.vm.CurrentState` reply from the same
`vm.get_power_state()` (`qubes/api/admin.py:160-161`, `:2693`); the list reply the client already
receives contains it, so no new information is used. The value is used only where `get_power_state()`
would otherwise have asked qubesd. The `admin.vm.List` call is synchronous, so events received after it
are applied afterwards and win, exactly as for objects created from the list today. Event-maintained
values are never overwritten, so a starting or stopping qube keeps its "Transient"/"Halting" state.
No qubesd or policy change (invariant 1). The consumers display which qubes run (qui-domains) or decide
which already-running qubes need a GUI daemon after a reconnect (qvm-start-daemon), with the same value
`CurrentState` would have returned.

### Verifier concerns addressed / remaining

- Fable + Gemini: fill only empty caches -> done, with a test and a mutation check.
- Gemini: only qui-domains and qvm-start-daemon re-read power states on `connection-established`
  (about 65 calls with 33 qubes), and with fix 1 also the disk space widget's first tick after it. This
  happens at every qubesd restart and also at every login, because the first events connection sends
  `connection-established` right after the helpers have loaded their qubes.
- Fable: open upstream PR core-admin-client#445 ("Refactor VMCollection") touches the same function; a
  rebase may be needed.

### release4.3

Does **not** apply: release4.3 `VMCollection` keeps the list in `_vm_list` (no `_vm_dict` /
`_vm_dict_initialized`, no type hints); a port is about 6 lines. Also, release4.3's dispatcher lacks 4
power events that `main` added in `6543311` ("Cache more power events": `domain-pre-shutdown`,
`domain-shutdown-failed`, `domain-suspended`, `domain-resumed`), so on 4.3 a cached "Halting" or
"Suspended" is not moved back to "Running" if a shutdown fails or a qube resumes. That limitation
exists today for values cached through `CurrentState`; filling from the list makes such a capture
happen at list time for all qubes. A 4.3 backport should therefore come together with (or after) a
backport of `6543311`. Neither backport is done here, as instructed. Test 014 uses
`domain-pre-shutdown` and would need another event on 4.3.

---

## Test suites and style checks (all touched modules)

| check | upstream | patched |
|---|---|---|
| desktop-linux-manager `pytest qui` (xvfb-run), round 2 on `969aa38` | 137 passed | 142 passed (also 142 after `git am` on a fresh clone, with core-admin-client `main` with or without fix 3) |
| same, round 1 on `61f1abe` | 123 passed | 127 passed |
| desktop-linux-manager `pytest qubes_config/tests qui` (the CI command), round 2 on `969aa38`, one run each | 442 passed, 1 skipped | 447 passed, 1 skipped |
| same, round 1 on `61f1abe`, repeated | 426 passed, 1 skipped, in 10 of 10 runs | 430 passed, 1 skipped, in 9 of 10 runs; 1 run aborted (see below) |
| desktop-linux-manager release4.3 `pytest qui`, core-admin-client 4.3.36 | 86 passed | 91 passed (4 commits, round 2; 90 in round 1) |
| core-admin-client full suite, upstream runner (`unittest discover`, xvfb-run) | Ran 892, OK (skipped=25, expected failures=2) | Ran 894, OK (skipped=25, expected failures=2) |
| black 26.12.0 `-l88 --check` (touched desktop-linux-manager files, rounds 1 and 2) | | unchanged |
| pylint (repo rc / CI command), each touched file compared with upstream (round 2: `decorators.py`, `test_domains.py` against `969aa38`) | existing `no-member`/`arguments-differ` messages about GTK calls | no new and no removed message in `disk_space.py`, `decorators.py`, `test_domains.py`; none in the new `test_disk_space.py`; core-admin-client `app.py` + `tests/app.py`: 0 before, 0 after |
| mypy core-admin-client `qubesadmin/app.py` | 67 errors (pre-existing) | same 67, identical list |

The one aborted patched run (the first full run) died with `Fatal Python error: Aborted` inside
`qubes_config/tests/test_global_config.py::test_global_config_init`, in a worker thread that builds GTK
widgets (`global_config.py perform_save -> reset -> populate_rule_lists`). That test ran before any test
touched by these patches, and the module does not import the changed code; GTK use from a thread is a
known source of random aborts. It did not repeat in the following runs. Recorded, not hidden.
Notes: `qubesadmin/tests/app.py::test_014_run_service_prefix_data` (upstream) fails under pytest
without `-s` on this host because it depends on whether stderr is a TTY; it passes under the upstream
runner and with `-s`, before and after.

---

## Not implemented (as instructed)

- **qui-devices "skip halted qubes" (2.B3).** Security-relevant: the microphone can be reported as
  attached to a halted qube (Fable, live `t_mic.sh`), and skipping halted qubes widens the startup race
  of qubes-issues#11303. It must be stacked on PR QubesOS/qubes-desktop-linux-manager#357 and needs an
  explicit upstream decision about the mic state; `_may_have_devices()` must also treat "NA" as unknown
  (Gemini).
- **qvm-start-daemon `feature.List` (finding 3).** Downgraded (18 ms of a 31 s lab start); needs a
  per-option `Get` fallback when `admin.vm.feature.List` is denied, or security options such as the
  secure copy/paste keys would be dropped.
- **Qube Manager (finding 4).** The "outdated" check is security-relevant and must stay on start and
  shutdown events.
- **Stats stream while hidden (7e).** Downgraded.

## What I did in the lab (read-only)

- One headless run of `harness/live_check.py` in the lab dom0 (2026-12-08 02:50 UTC, piped over stdin,
  as the session user with `DISPLAY=:0`), lasting about 10 s: `Gtk.StatusIcon` replaced by a stub
  (nothing appeared in the tray), `register()` and notifications stubbed (no D-Bus name taken), timers
  captured instead of started, one `admin.Events` connection for 4 s. Only Admin API reads.
- No dom0 file written or replaced, no package installed, no service or widget restarted, no qube
  created, started or stopped. Afterwards no harness process was left and the qubesd journal had no
  warning for that window.
- Local `/tmp` was not used; small working copies were kept under
  `/home/user/qubes-perf1/broad-review/tmp-dom0-desktop/` and deleted at the end.

## Files

- Clones/branches: `impl/dom0-desktop/qubes-desktop-linux-manager` and `impl/dom0-desktop/qubes-core-admin-client`
  (branch `perf/dom0-desktop`). The desktop-linux-manager clone also keeps the scratch branch
  `r43-check-dlm` (release4.3 + the 4 round-2 commits, context conflicts resolved) used for the
  release4.3 check, `perf/dom0-desktop-rebased-pre-hardening` (`824ce7e`, rebased fourth commit
  before the round-2 hardening, used for its pre-fix run) and `perf/dom0-desktop-before-rebase`
  (round-1 branch tip on `61f1abe`).
- Commit messages: `impl/dom0-desktop/msgs/`; `git format-patch` output: `impl/dom0-desktop/export/`.
- Harnesses: `impl/dom0-desktop/harness/{ds_harness.py,b1_compare.py,b1_hover.py,live_check.py,prepost.sh,prepost2.sh,mutants.sh,pylint_cmp.sh}`
  (`prepost2.sh` and `mutants.sh` are round 2 and run pytest under the `systemd-run` memory limit).
  They expect worktrees named `wt-dlm-upstream`, `wt-cac-upstream`, ... (`git worktree add`); those
  scratch worktrees and the tool venv (black, pylint, mypy) were removed after the runs to save disk.
  gbulb for the tests stays in `impl/dom0-desktop/pydeps`.
- Raw outputs: `impl/dom0-desktop/logs/` (round 2: `prepost-rebased-969aa38.log`,
  `mutation-hardening.log`, `full-969aa38-*.log`; round 1: `prepost.log`, `live-check-lab-20261208T0250Z.out`,
  `b1-tooltips-*.json`, `cac-*-unittest.log`, `full-*.log`, `flake-runs.txt`, pylint/mypy lists).
