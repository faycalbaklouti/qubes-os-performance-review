# Adversarial Verification Report — `impl-maintenance-and-dom0-desktop` (`gemini`)

Reviewed implementation reports:
- `/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-maintenance.md`
- `/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-dom0-desktop.md`

Prior design reviews checked for binding corrections:
- `notes/verify-maintenance-fable.md`, `notes/verify-maintenance-gemini.md`
- `notes/verify-dom0-desktop-fable.md`, `notes/verify-dom0-desktop-gemini.md`

Clones & branches audited under `/srv/qubes-lab/runs/perf-broad-20261208/`:
- `impl/maintenance/`: `qubes-core-admin-client` (`93840cc60df0`), `qubes-core-admin` (`0aa8b8e75026`), `qubes-core-admin-linux` (`38be5723a13f`, `cd5dd0a7b8a5`), `qubes-desktop-linux-manager` (`8cbbf07a09d4`) on `perf/maintenance`
- `impl/dom0-desktop/`: `qubes-desktop-linux-manager` (`be7b8c3`, `9ee965d`, `771b68a`, `4aef464`), `qubes-core-admin-client` (`1e5b4b3`) on `perf/dom0-desktop`
- Exported patches: all 10 files under `patches/<repo>/`

Method: line-by-line diff & surrounding-source audit, secret scan (`0` matches across all 10 patches), clean `git am` tree-equality check onto `origin/main` (`0` diff lines on every branch, plus combined `maintenance` + `dom0-desktop` `git am` conflict check on shared repos `qubes-core-admin-client` and `qubes-desktop-linux-manager`: clean), and independent parent-fail -> commit-pass unit-test re-runs on AWS strictly inside `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 -- <cmd>`. The live Qubes lab was **not** touched.

---

## Summary Verdict Table

| # | Repo | Commit | Summary | Template Verdict | PR Verdict | Key Evidence / Notes |
|---|---|---|---|---|---|---|
| M1 | `qubes-core-admin-client` | `93840cc60df0` | `qvm-template`: `rpm2archive -n` + plain `tar` | **CONFIRMED** | **Ship as draft PR** | Parent: `FAILED (failures=2)` (`test_012`, `test_003` `\x1f\x8b`) -> Commit: `145 OK (skipped=2)`. `Requires: rpm >= 4.17` added; `verify_rpm()` untouched on every path. |
| M2 | `qubes-core-admin` | `0aa8b8e75026` | `tarwriter`: whole-zero-buffer fast path | **CONFIRMED** | **Ship as draft PR** | Parent: `FAILED` (`test_022`: `3200 != 800`) -> Commit: `15 OK`. `readinto(buf)` precedes check, preserving exact partial-tail semantics. |
| M3a | `qubes-core-admin-linux` | `38be5723a13f` | `vmupdate`: accept only finite `0..100` progress | **CONFIRMED** | **Ship as draft PR** | Parent: `3 failed, 7 passed` (`nan`/`inf` accepted, whitespace `IndexError`) -> Commit: `10 passed`. Ordered before M3b so no commit crashes on `nan`/`inf`. |
| M3b | `qubes-core-admin-linux` | `cd5dd0a7b8a5` | `vmupdate`: print only changed bar at whole `%` | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed, 48 passed` (`14436 <= 1212`) -> Commit: `49 passed`. `math.isfinite` guard in `_print()`, dead `TerminalMultiBar` + 7 stale `@patch` mocks removed. |
| M3c | `qubes-desktop-linux-manager` | `8cbbf07a09d4` | `qui-updater`: ignore non-finite progress | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed, 88 passed` (`OverflowError` on `inf`) -> Commit: `89 passed`. Clamps finite values to `0..100`; no inflated security claim. |
| D1a | `qubes-desktop-linux-manager` | `be7b8c3` | `qui-disk-space`: `EventsDispatcher` for post-login qubes | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed` (no dispatcher; untouched widget misses new qubes) -> Commit: `1 passed`. `app` reference kept alive in `main()`; disk usage never cached. |
| D1b | `qubes-desktop-linux-manager` | `9ee965d` | `qui-disk-space`: keep 120-s timer after failed check | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed, 1 passed` (`QubesDaemonCommunicationError` kills GLib timer) -> Commit: `2 passed`. Logs error and returns `True`. |
| D1c | `qubes-desktop-linux-manager` | `771b68a` | `qui-disk-space`: read `usage_details` once per pool/tick | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed, 2 passed` (3 `UsageDetails` calls/pool) -> Commit: `3 passed` (1 call/pool; live freshness on next tick verified). |
| D2 | `qubes-desktop-linux-manager` | `4aef464` | `qui-domains`: defer halted-qube storage read to `query-tooltip` | **CONFIRMED** | **Ship as draft PR** | Parent: `1 failed, 15 passed` (startup `volume.*` calls on halted qubes) -> Commit: `16 passed` (`qui` suite `127 passed`). Optional polish note below. |
| D3 | `qubes-core-admin-client` | `1e5b4b3` | `app`: fill empty `_power_state_cache` from `admin.vm.List` | **CONFIRMED** | **Ship as draft PR** | Parent: `FAILED` (unexpected `CurrentState`) -> Commit: `2 OK` (`68 OK` in `tests.app`). Mutation removing `is None` guard fails `test_014` & `test_050`. |

All rejected or deferred design items (`zstd` default backup compression, dom0 `qubes-update-check=0` cross-qube covert channel, parallel restore `scrypt` without authenticated RAM gate, speculative `scrypt` pre-spawn, `qui-devices` skip-halted-qubes with ghost-mic/`"NA"`/`#357` dependency, `qvm-start-daemon` `feature.List` without `Get` fallback, Qube Manager `is_outdated` removal) were properly **left unimplemented**.

---

## Per-Commit Verification (`maintenance`)

### M1. `qubes-core-admin-client` `93840cc60df0`
*`qvm-template: don't gzip the template payload only to unpack it again`*
- **Diff & packaging (`+67/-9`)**: Minimal and atomic. `qubesadmin/tools/qvm_template.py:846,851` and `qubesadmin/tools/qvm_template_postprocess.py:105,110` switch `['rpm2archive', '-'] | ['tar', 'xz...']` to `['rpm2archive', '-n', '-'] | ['tar', 'x...']`. `rpm_spec/qubes-core-admin-client.spec.in:31` adds `Requires: rpm >= 4.17` on the main package (which ships `%{_bindir}/qvm-*` at `:88`), addressing Fable's backport correction. Benchmark claims in the commit message are honestly scoped to single-core pipeline times (`6.7 s -> 0.4 s`, `6.8 s -> 0.5 s` on 167 MB).
- **Pre/post test (`MemoryMax=4G`)**:
  - `93840cc60df0^`: `test_012_extract_rpm_uncompressed` and `test_003_import_root_img_tar_uncompressed` fail (`AssertionError: b'\x1f\x8b' == b'\x1f\x8b' : rpm2archive output is gzip-compressed`; `FAILED (failures=2)` on new tests, 7 failures including `test_010`/`test_011`).
  - `93840cc60df0`: `Ran 145 tests in 0.361s — OK (skipped=2)`.
- **Security**: Signature and digest verification before extraction is untouched on every path (`install`, `reinstall`, `upgrade`, `downgrade` -> `verify_rpm()` running `rpmkeys --checksig` with `_pkgverify_level all` at `qvm_template.py:800-824`; downloaded and cached RPMs ignore `--nogpgcheck`, local `.rpm` files verify unless `--nogpgcheck` is explicitly passed, unchanged). GNU `tar` path scoping (`.{PATH_PREFIX}/{name}/`), `--exclude` filters, and `-O` stdout streaming in `import_root_img()` are unchanged.
- **Verdict**: **Ship as draft PR**.

### M2. `qubes-core-admin` `0aa8b8e75026`
*`tarwriter: check a whole zero buffer at once when building the sparse map`*
- **Diff (`+94/-0`)**: Minimal 9-line fast path in `qubes/tarwriter.py:96,105-112`: `if buf_len == BUF_SIZE and buf == zero_buf:` (single C-level `bytearray == bytes` `memcmp` per full 400 KiB zero buffer). Because `input_file.readinto(buf)` (`:102`) already overwrites all `BUF_SIZE` bytes of `buf` with `0x00` before the fast-path check, even upstream's partial-tail leftover-byte behavior (`buf[buf_len:512]` retaining bytes from the prior read) stays bit-for-bit identical after both data and all-zero buffers.
- **Pre/post test (`MemoryMax=4G`)**:
  - `0aa8b8e75026^`: `test_020` and `test_021` pass (confirming exact equivalence); `test_022_sparse_map_zero_buffers` fails (`AssertionError: 3200 != 800`).
  - `0aa8b8e75026`: `Ran 15 tests in 0.487s — OK`.
- **Security**: Byte-identical sparse maps and tar output; no new parsing or trust-boundary change.
- **Verdict**: **Ship as draft PR**.

### M3a. `qubes-core-admin-linux` `38be5723a13f`
*`vmupdate: accept only finite progress values from qubes`*
- **Diff (`+157/-10`)**: Adds `QubeConnection._parse_progress(line)` (`vmupdate/qube_connection.py:365-380`), parsing `float(words[-1])`, requiring `math.isfinite(progress)`, and clamping to `[0.0, 100.0]`. Empty/whitespace-only lines (`if not words: return None`) and non-finite tokens return `None` and are emitted as `FormatedLine(self.qube.name, "err", line)` text, fixing both the `nan`/`inf` pass-through and the pre-existing `IndexError` on whitespace-only stderr lines. Placed **before** M3b so git bisect never hits a `ValueError`/`OverflowError` crash in dom0.
- **Pre/post test (`MemoryMax=4G`)**:
  - `38be5723a13f^`: `3 failed, 7 passed` (`test_progress_from_qube_is_finite_and_limited`, `test_text_from_qube_is_not_progress`, `test_progress_from_qube_printed_for_gui`).
  - `38be5723a13f`: `10 passed in 0.03s`.
- **Security**: `_limited_lines()` (`MAX_LINE_BYTES`, `MAX_OUTPUT_LINES`, `MAX_OUTPUT_BYTES`) and `ProcessResult.sanitize_output(untrusted_line, single=True)` (`:338-339`) still run before `_parse_progress(line)`. Strictly tightens dom0 validation of untrusted qube stderr.
- **Verdict**: **Ship as draft PR** (commit 1/2 with M3b).

### M3b. `qubes-core-admin-linux` `cd5dd0a7b8a5`
*`vmupdate: print only the progress bar that changed`*
- **Diff (`+79/-44`)**: `SimpleTerminalBar` (`vmupdate/update_manager.py:176-247`) tracks `self._printed: tuple[str, int | None] | None` and prints only its own line when `(self.desc, percent)` changes. Applies all verifier corrections:
  1. Defense-in-depth `if self.progress is not None and math.isfinite(self.progress): percent = int(self.progress)` in `_print()` (`:232-233`).
  2. Removes dead `TerminalMultiBar` / `PARENT_MULTI_BAR` and removes the 7 stale `@patch("vmupdate.update_manager.TerminalMultiBar.print")` decorators in `vmupdate/tests/test_vmupdate.py` (also eliminating upstream's `mypy` error).
  3. Verified across 10,000 random monotone float sequences and edge powers `m * 2^e` (`e in -60..6`) that `p += (k - p)` in IEEE-754 never rounds below integer `k in 1..100` (`0` boundary or `100.0` misses), and `AdminVM` `reset()` (`self.progress = None`) + `DOWNLOAD_ONLY` preserve exact `qui-updater` and `qubes-dom0-update` semantics.
- **Pre/post test (`MemoryMax=4G`)**:
  - `cd5dd0a7b8a5^` (`38be5723a13f`): `FAILED vmupdate/tests/test_vmupdate.py::test_progress_lines_grow_linearly` (`14436 <= 1212`; `1 failed, 48 passed`).
  - `cd5dd0a7b8a5`: `49 passed in 0.30s`.
- **Security**: Dom0-internal formatting change only; eliminates `2 * N` line amplification of untrusted progress updates while keeping sanitization and final update statuses intact.
- **Verdict**: **Ship as draft PR** (commit 2/2 with M3a).

### M3c. `qubes-desktop-linux-manager` `8cbbf07a09d4`
*`qui-updater: ignore progress values that are not finite numbers`*
- **Diff (`+38/-1`)**: `ProgressPage.handle_err_line()` (`qui/updater/progress_page.py:275-278`) checks `math.isfinite(percent)` and clamps `int(min(max(percent, 0.0), 100.0))`, preventing `OverflowError` on `inf`/`1e999` from terminating the `read_stderrs` task when paired with an older `qubes-vm-update`.
- **Pre/post test (`MemoryMax=4G`)**:
  - `8cbbf07a09d4^`: `FAILED qui/updater/tests/test_progress_page.py::test_handle_err_line_progress_values` (`OverflowError`, `1 failed, 88 passed`).
  - `8cbbf07a09d4`: `89 passed in 2.72s`.
- **Security**: `_sanitize_line()` runs first (`:271`), unchanged; pure robustness hardening with no inflated security claim.
- **Verdict**: **Ship as draft PR**.

---

## Per-Commit Verification (`dom0-desktop`)

### D1a. `qubes-desktop-linux-manager` `be7b8c3`
*`Disk space widget: check qubes created after it started`*
- **Diff (`+94/-6`)**: `DiskSpace.__init__(self, qubes_app, dispatcher, **properties)` (`qui/tray/disk_space.py:367-391`) and `main()` (`:542-556`) wire up `qubesadmin.events.EventsDispatcher(qubes_app)` on the `GLibEventLoopPolicy` / `gbulb` loop via `qui.utils.run_asyncio_and_show_errors()`, keeping `app` alive until the loop exits (`del app` at `:555`, fixing the GC-root issue noted by both verifiers).
- **Pre/post test (`MemoryMax=4G`)**:
  - `be7b8c3^`: `FAILED qui/tests/test_disk_space.py::test_qube_created_later_is_checked` (`TypeError` on 3-arg init; untouched 1-arg widget leaves `VMCollection` frozen at login and never checks `new-qube`).
  - `be7b8c3`: `1 passed in 0.06s`.
- **Security**: Disk usage is **never** cached across ticks (`Pool.usage_details` and `Volume.size`/`.usage` query `qubesd` live on every refresh). Only the VM list (`domain-add`/`domain-delete`), power state, and `template` property come from `qubesadmin`'s standard event-maintained cache (flushed on `connection-established`). Restores missing >90% disk-space warnings for qubes and `dispNNNN` disposables created after login.
- **Verdict**: **Ship as draft PR** (commit 1/3 of `qui-disk-space` series).

### D1b. `qubes-desktop-linux-manager` `9ee965d`
*`Disk space widget: keep checking after a failed refresh`*
- **Diff (`+36/-2`)**: Wraps `self.check_disk_usage()` inside `refresh_icon()` (`qui/tray/disk_space.py:395-402`) in `try ... except Exception: logger.exception("Failed to check disk usage")` and unconditionally returns `True`, fixing the bug identified in design review where a single `QubesDaemonCommunicationError` during a `qubesd` restart permanently killed the 120-s GLib timer.
- **Pre/post test (`MemoryMax=4G`)**:
  - `9ee965d^` (`be7b8c3`): `FAILED qui/tests/test_disk_space.py::test_refresh_survives_qubesd_error` (`QubesDaemonCommunicationError`).
  - `9ee965d`: `2 passed in 0.07s`.
- **Security**: Preserves disk-full warning availability across `qubesd` restarts (Brief Invariant 4).
- **Verdict**: **Ship as draft PR** (commit 2/3 of `qui-disk-space` series).

### D1c. `qubes-desktop-linux-manager` `771b68a`
*`Disk space widget: read the usage of each pool once per refresh`*
- **Diff (`+45/-4`)**: `PoolWrapper.__init__` (`qui/tray/disk_space.py:181-186`) reads `self.usage_details = self._get_attribute("usage_details", {})` once and extracts `data_size` / `data_usage` directly. Verified against `qubesadmin/storage.py:376-393`: `Pool.usage_details` returns `dict[str, int]` uncached from `admin.pool.UsageDetails` and converts `QubesDaemonAccessError` into `QubesPropertyAccessError` (`AttributeError`), so `getattr(..., {})` yields `size = None, usage = None` on access error and sets `has_error = True` on `StoragePoolException` identically to before.
- **Pre/post test (`MemoryMax=4G`)**:
  - `771b68a^` (`9ee965d`): `FAILED qui/tests/test_disk_space.py::test_refresh_reads_each_pool_once` (12 `UsageDetails` calls instead of 4; `1 failed, 2 passed`).
  - `771b68a`: `3 passed in 0.08s` (also asserts next-tick warning when pool/volume usage rises to 97%/95%, proving zero cross-tick caching).
- **Security**: Identical values and error handling; disk usage read fresh on every tick.
- **Verdict**: **Ship as draft PR** (commit 3/3 of `qui-disk-space` series).

### D2. `qubes-desktop-linux-manager` `4aef464`
*`qui-domains: read the disk usage of a qube when its tooltip is shown`*
- **Diff (`+47/-3`)**: `DomainDecorator.VMName` (`qui/decorators.py:63-66,164-176,214-218`) connects `query-tooltip` for non-`AdminVM` rows and skips `get_disk_utilization()` / `volumes["private"].size` until `storage_changed=True` (startup for already-running qubes in `initialize_menu()`, or first `on_query_tooltip` hover for halted qubes). Does not turn 7a (`refresh_tooltips`) into periodic polling, and fixes 7b (`0`-byte usage re-queried on every event) via `self.cur_storage is None`.
- **Pre/post test (`MemoryMax=4G`)**:
  - `4aef464^` (`771b68a`): `FAILED qui/tests/test_domains.py::test_storage_read_when_tooltip_shown` (`1 failed, 15 passed`).
  - `4aef464`: `16 passed in 0.23s` (full `qui` test suite: `127 passed in 3.30s`).
- **Optional non-blocking polish note**: If `get_disk_utilization()` succeeds (`self.cur_storage` becomes a `float`) and `qubesd` disconnects in the sub-millisecond before `self.vm.volumes["private"].size` (`QubesDaemonCommunicationError`), `self.cur_storage` would be non-`None` while `self.max_storage` remained `None`, causing a later `self.cur_storage / self.max_storage` to hit `TypeError`. Checking `self.cur_storage is None or self.max_storage is None` in `:174` and `:215` (or assigning both attributes after both reads finish) would close even that transient-disconnect corner case. Not a blocker.
- **Security**: Only defers read-only `admin.vm.volume.{List,Info}` calls for halted rows; `outdated` and `updates-available` icons and tooltip state stay immediate and event-driven.
- **Verdict**: **Ship as draft PR**.

### D3. `qubes-core-admin-client` `1e5b4b3`
*`app: take power states from admin.vm.List when none is cached`*
- **Diff (`+48/-0`)**: `VMCollection.refresh_cache()` (`qubesadmin/app.py:120-131`) populates `vm._power_state_cache` from `self._vm_dict[vm.name].get("state")` when `self.app.cache_enabled` **and `vm._power_state_cache is None`**. Directly enforces both verifiers' race fix so event-maintained states (`"Halting"` after `domain-pre-shutdown`, `"Transient"` after `domain-pre-start`) are never overwritten when `refresh_cache()` runs on another qube's `domain-add`/`domain-delete`.
- **Pre/post & mutation test (`MemoryMax=4G`)**:
  - `1e5b4b3^`: `FAILED` (`test_013_refresh_fills_power_state_cache`: `AssertionError: Unexpected call ('vm1', 'admin.vm.CurrentState', None, None)`).
  - `1e5b4b3`: `Ran 2 tests in 0.000s — OK` (`qubesadmin.tests.app`: `Ran 68 tests in 0.060s — OK`).
  - Mutation check (`if vm._power_state_cache is None:` -> `if True:`): `FAILED (failures=2)` (`test_014_refresh_keeps_cached_power_state` `'Running' != 'Halting'` and `test_050_automatic_reset_cache` `'Halted' != 'Running'`).
- **Backport note**: As accurately documented in `impl-dom0-desktop.md`, `release4.3` lacks `6543311` (*"Cache more power events"*), so any 4.3 backport must include `6543311`.
- **Security**: `admin.vm.List` and `admin.vm.CurrentState` call the same `vm.get_power_state()` in `qubesd` (`qubes/api/admin.py:161, 2693`); synchronous `qubesd_call` preserves event ordering; event-maintained states are never overwritten.
- **Verdict**: **Ship as draft PR**.
