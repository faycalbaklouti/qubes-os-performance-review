# Adversarial Verification Report — `maintenance` (`gemini`)

- **Report reviewed**: `notes/maintenance.md` + artifacts/diffs in `maintenance/`
- **Upstream sources checked**: `qubes-core-admin` `73933dd1f5c4`, `qubes-core-admin-client` `9bd168a0688e`, `qubes-core-admin-linux` `a2ff2c3b2864`, `qubes-core-agent-linux` `573c5c057134`, `qubes-desktop-linux-manager` `61f1abeab488`, `qubes-mgmt-salt-dom0-virtual-machines` `e0836d5424d9`
- **Live environments checked (read-only)**:
  - Nested lab `dom0` (Qubes 4.3.2, `rpm-4.20.1-1.fc41.x86_64`, `scrypt 1.3.3`, `/tmp` tmpfs 2.0 GiB, `qubesd.service` `PrivateTmp=no`, `qvm-features` on default service/app qubes)
  - Real hardware `disp4869` (`/qubes-vm-type=AppVM`, `/type=DispVM`, `/qubes-vm-persistence=none`, `qubes-update-check.service` systemd accounting)
  - Single-core (`taskset -c 0`, <=256 MiB, self-cleaning) unit-test and adversarial PoC runs on AWS host

---

## Summary Verdict Table

| # | Finding in `maintenance.md` | Verdict | Key Reason / Required Corrections |
|---|---|---|---|
| 1 | Template install `rpm2archive` gzip round-trip (×2) (`proposed-qvm-template-rpm2archive-n.diff`) | **CONFIRMED-WITH-CORRECTIONS** | Bottleneck, `rpm2archive -n` availability (`rpm 4.20.1` in R4.3 dom0), identical `tar` sanitization, and 143 unit tests confirmed. **Corrections**: (1) explicit `--nogpgcheck` on a *local* `.rpm` skips `rpmkeys --checksig` (`qvm_template.py:800`), unlike downloaded/cached RPMs which always verify GPG+digests (though `-n` does not weaken `rpm2archive`'s own payload digest checks); (2) `6.3 min -> 20 s` is pipeline stage time, not full `qvm-template install` wall time (excludes download, 20 GiB volume write, appmenu boot). |
| 2 | Backups capped by single-core `gzip` & sequential per-100 MiB `scrypt` KDF | **DOWNGRADED** | Measurements & bottleneck **CONFIRMED**, but **Fix (a) (`zstd` default) REJECTED / DOWNGRADED** as a security-relevant restore availability regression on Qubes R4.2/R4.1, offline pre-`4.3.28` R4.3.0 ISOs (`#10489`, commit `01e4523` Dec 2025), and minimal emergency rescue media (`#8211`), plus `qubes-core-dom0.spec.in` lacks `Requires: zstd`. **Fix (b)** (2 concurrent KDFs) is unprototyped and risks dom0 OOM without a `MemAvailable` guard. |
| 3 | Updater progress `O(N^2)` output & ~2.56M GTK updates (`proposed-vmupdate-progress-lines.diff`) | **DOWNGRADED** | Quadratic output & sanitization preservation **CONFIRMED**, but prototype patch introduces a **cross-qube update DoS crash in dom0**: an untrusted qube writing `nan` or `inf` to stderr passes `QubeConnection._collect_stderr` (`float(line)`) and crashes `SimpleTerminalBar._print_if_changed()` (`int(self.progress)` -> uncaught `ValueError`/`OverflowError`, aborting updates for all qubes; unpatched survived). Also leaves `TerminalMultiBar` dead code (breaking `@patch` in 7 `test_vmupdate.py` tests), steps CLI `tqdm` for `dom0` by 1% instead of 0.01%, and benchmarks worst-case 10,000 ticks/qube. |
| 4 | Backup buffering in `qubesd` & `/tmp` tmpfs (`proposed-backup-bounded-buffer.diff`) | **CONFIRMED-WITH-CORRECTIONS** | Unbounded `StreamWriter` + 12×100 MiB `/tmp` tmpfs staging confirmed; **1.5× scrypt speedup retraction is accurately reflected**. **Corrections/bugs in diff**: (1) RAM reduction is `~0.86–0.95 GiB`, not `1.2 GiB` (`Queue(2)` still keeps up to 4×100 MiB = 400 MiB in `/tmp`); (2) `start_next()` spawns a **wasted speculative `scrypt` KDF** (3.5–5 s CPU + ~0.5 GiB RAM) on ~82.6% of volumes (final chunk `17.4–100 MiB`) then kills it (`scrypt_started=2` for 1-chunk `3145727 B` in `check_split.py`); (3) unpinned `scrypt` calibrates under active streaming contention, shifting `p` lower (`{p=3:1,p=4:6} -> {p=3:2,p=4:5}`); (4) `_discard_scrypt` catches `Exception`, missing `asyncio.CancelledError` (`BaseException`), leaking orphaned `scrypt` + unclosed PTY on cancellation. |
| 5 | `qubes-update-check` runs 5 min after boot in all qubes/disposables; proposed dom0 `qubes-update-check=0` suppression | **DOWNGRADED** | Dead `DispVM)` branch (`qubes-sysinit.sh:37` vs `r3compatibility.py:49-57`) and real-hardware `3.23 s CPU / 294 MB` cost **CONFIRMED**. **Downgraded because**: (1) impact falsely includes `sys-net` (`sys-net` and `sys-usb` already disable `qubes-update-check` by default in `qvm/sys-net.sls:54`, `sys-usb.sls:71` and live dom0); (2) dom0 writing `qubes-update-check=0` based on `template.features['updates-available']` creates a **new 1-bit cross-qube covert channel** from any online AppVM (`qubes.NotifyUpdates` allowed for `@anyvm`) into offline/`vault` qubes sharing the template (**violates Brief Invariants 1 & 2**); (3) because `qubes-sysinit.sh` reads `/qubes-service/` only at boot, clearing a **stale** `updates-available` flag without a template volume commit leaves long-running qubes (`outdated_volumes == []`) with their `2d` periodic update check permanently disabled until reboot. |
| 6 | Restore decrypts one chunk at a time (`restore.py:1584`) | **CONFIRMED-WITH-CORRECTIONS** | Sequential bottleneck (`20.5–21.8 s` lab, `24.0 -> 14.4 s` 2-way microbenchmark) and authentication-before-extraction property confirmed (provided `scrypt dec` still writes to files and checks `returncode == 0` in order before `to_extract.put`, never streaming unauthenticated plaintext into `tar`). **Corrections**: (1) backup's `<=0.125 * source_RAM` can exceed restore dom0's `MemAvailable` when migrating from a higher-RAM dom0 — `restore.py` must read `logN, r` (`128 * r * 2**logN`) from the chunk header before running 2 KDFs; (2) tighter `tmpdir` `-w 500M` disk reserve (`restore.py:1068`). |
| 7 | Backup sparse-map scan checks every 512 B in Python (`proposed-tarwriter-fastzero.diff`) | **CONFIRMED** | Code (`tarwriter.py:84-122, 179`), modest impact (`~1–2%` of backup), 9-line diff, 12/12 upstream tests, odd-size tail/hole equivalence, and 1-core speedup (`0.52 -> 0.14 s/GiB`, 3.7×) independently confirmed with zero security change. |

---

## Detailed Verification Per Finding

### Finding 1 — `qvm-template` / `qvm-template-postprocess`: `rpm2archive -n` + plain `tar`
**Verdict: CONFIRMED-WITH-CORRECTIONS**

1. **Code & dom0 package verification**:
   - `qubes-core-admin-client/qubesadmin/tools/qvm_template.py:844-852` (`extract_rpm`) runs `['rpm2archive', "-"]` into `['tar', 'xz', '-C', target, f'.{PATH_PREFIX}/{name}/', '--exclude=root.img.part.?[!0]', '--exclude=root.img.part.[!0]0']`.
   - `qubesadmin/tools/qvm_template_postprocess.py:103-115` (`import_root_img`) runs `['rpm2archive', '-']` into `['tar', 'xzSOf', '-', '--wildcards', '*/root.img.part.*']` into `['tar', 'xSOf', '-']`.
   - Verified in live lab `dom0`:
     ```text
     rpm-4.20.1-1.fc41.x86_64
     Usage: rpm2archive [OPTIONS]* <FILES>
       -n, --nocompression     create uncompressed archive
     ```
     (`-n` landed upstream in RPM 4.17.0 in 2021, so Fedora 35+ and Debian 12+ admin VMs also support it.)
   - Not fixed upstream (`git log` checked through `9bd168a0688e`).

2. **Security check — RPM signature/digest verification on every path & `tar` sanitization**:
   - **Subcommands**: `install`, `reinstall`, `downgrade`, and `upgrade` (`qvm_template.py:1828-1838`) all route through `install()`.
   - **Downloaded & cached repo RPMs (`qvm_template.py:725-755, 1058-1090, 1280-1287`)**:
     - Fresh downloads stream through `rpmcanon --dbpath=rpmdb_dir` (canonicalizing and verifying signatures/digests before writing `target_temp`), and `download()` **explicitly ignores `--nogpgcheck`** (`Warning: --nogpgcheck is ignored for downloaded templates`) and calls `verify_rpm(target_temp, repo_key, template_name=name)` (`nogpgcheck=False`), which runs `rpmkeys --dbpath=... --define=_pkgverify_level all --define=_pkgverify_flags 0x0 --checksig -` and requires exact output `b'-: digests signatures OK\n'` before `os.rename(target_temp, target)`.
     - Pre-existing cached RPMs in `args.cachedir` (`os.path.exists(target)` at `:1058-1064`) likewise call `verify_rpm(target, repo_key, template_name=name)` with `nogpgcheck=False`.
   - **Correction 1 — Local `.rpm` files (`@commandline`) with `--nogpgcheck` (`qvm_template.py:800-824, 1160, 1207-1215`)**:
     - Without `--nogpgcheck` (the default), local `.rpm` files go through the same `rpmkeys --checksig` (`_pkgverify_level all`) check before `extract_rpm()`.
     - However, `maintenance.md:106` (*"and `rpmkeys --checksig` runs for local files"*) omits that when an administrator explicitly passes `--nogpgcheck` with a local `.rpm` file, `verify_rpm()` skips `rpmkeys --checksig` completely and only parses the RPM header via `tset.hdrFromFdno(fd)` with `RPMVSF_MASK_NOSIGNATURES` (checking header digest only, not payload digest).
     - Even in that explicit `--nogpgcheck` local-file case, adding `-n` to `rpm2archive` does **not** weaken payload verification: `rpm2archive` with and without `-n` uses the identical librpm payload reader and per-file digest check (tested on a 1-byte payload-corrupted RPM: identical non-zero failure exit on both `rpm2archive -` and `rpm2archive -n -`).
   - **`tar` member handling/sanitization**:
     - Identical archive entries (`tar tvf -` verified byte-for-byte metadata match) and identical GNU `tar` flags except dropping `z`. `extract_rpm` keeps GNU `tar`'s default extraction sanitization (stripping leading `/`, rejecting `..`, delayed directory permissions) restricted to `.{PATH_PREFIX}/{name}/`; `import_root_img` writes to stdout (`-O`) into `import_data_with_size` and never creates filesystem entries in dom0.

3. **Evidence, arithmetic & patch verification**:
   - Scaling arithmetic (`(34.04 + 36.47) * (5,903,711,104 / 1,096,151,972) = 379.8 s = 6.33 min` vs `(1.49 + 2.31) * 5.386 = 20.5 s`) is consistent.
   - Independent 1-core (`taskset -c 0`) 64 MiB template-shaped RPM microbenchmark on AWS confirmed the ~10–20× stage speedup and identical reconstructed `root.img` SHA-256:
     ```text
     extract upstream: wall=2.39 user=2.27 sys=0.12
     extract -n:       wall=0.12 user=0.06 sys=0.05
     import upstream:  wall=2.55 user=2.36 sys=0.18
     import -n:        wall=0.26 user=0.16 sys=0.10
     sha256 match: YES (da06b3a4586fafd4d726cdb1b01c48ce1790c87407fbbca338bf4ddcf5dcc8bd)
     ```
   - **Correction 2**: Note that in the author's multi-core 1.10 GB run (`wall=34.04 user=39.99`), `rpm2archive` and `tar xz` overlapped across 2 cores, and `import_root_img` in a real dom0 also streams 20 GiB of sparse-expanded logical bytes (`tar xSOf -` cannot seek on stdout) through `qubesd` into LVM/storage plus starts the template for appmenus; `6.3 min -> 20 s` is specifically the pipeline CPU/stage cost, saving ~5–6 minutes of real install time.
   - `proposed-qvm-template-rpm2archive-n.diff` applies cleanly and passes `Ran 143 tests in 0.313s — OK (skipped=2)`.

---

### Finding 2 — Backup throughput: default `gzip` vs `zstd` & sequential `scrypt` KDF
**Verdict: DOWNGRADED** (measurement **CONFIRMED**; Fix (a) `zstd` default **DOWNGRADED / REJECTED** on restore availability; Fix (b) unprototyped & memory-risky)

1. **Code & evidence check**:
   - `qubes/backup.py:55` (`DEFAULT_COMPRESSION_FILTER = "gzip"`), `:339` (`chunk_size = 100 MiB`), `:626-685` (sequential `launch_scrypt("enc", ...)` per chunk).
   - Lab logs (`lab-evidence/sample-gzip.log`, `sample-zstd.log`) and arithmetic check out (`44.7 s` gzip vs `25.6 s` zstd; `max_scrypt=1` throughout).

2. **Why Fix (a) (`DEFAULT_COMPRESSION_FILTER = "zstd"`) is a security-relevant availability regression**:
   - Git history of `qubes-core-admin-client` shows:
     - `ccb5668` (*"Enable more common compression filters for restoring"*, **2025-04-02**, Qubes R4.3 only) added `OPTIONAL_COMPRESSION_FILTERS = ('lzma', 'pigz', 'zstd', 'zstdmt')` to `restore.py`.
     - `01e4523` (*"Include zstd package"*, **2025-12-24**, `v4.3.28`, resolving `#10489`) added `Requires: zstd` to `qubes-core-admin-client` **after** users reported that fresh Qubes R4.3 installations could not restore `zstd` backups!
   - Changing the **default** backup compression to `zstd` causes three concrete availability regressions during disaster/compromise recovery (violating Brief Invariant 4):
     1. **Unreadable on Qubes R4.2 and earlier**: `zstd` is neither preinstalled in R4.2 dom0 nor in R4.2's `KNOWN_COMPRESSION_FILTERS` (`('gzip', 'bzip2', 'xz')`), so GUI restore rejects the backup outright and CLI restore fails unless `zstd` is somehow installed in dom0 and `--compress-filter=zstd` is forced.
     2. **Offline fresh-install catch-22 on pre-`4.3.28` R4.3.0 ISOs**: Restoring onto an offline fresh installation from an un-updated R4.3.0 ISO (where `sys-net`/templates are inside the backup being restored) fails with `"Optional 'zstd' compression filter is not installed"` when dom0 has no network path to install `zstd` (`#10489`).
     3. **Non-Qubes emergency restore (`backup-emergency-restore-v4`)**: Older or minimal initramfs/rescue live media universally include `gzip`/`gunzip` but not always `zstd` (explicitly raised by `andrewdavidwong` and `alimirjamali` in `#8211`, where `alimirjamali` concluded against forcing `zstd` by default).
   - Packaging gap: `qubes-core-admin/rpm_spec/qubes-core-dom0.spec.in` (which ships `qubesd` / `qubes/backup.py`) does not declare `Requires: zstd` directly.
   - Note: Using multi-threaded `pigz` as the compressor while emitting standard `gzip` streams (`compression-filter=gzip`, cf. `#8291`) would accelerate compressible backups on multi-core dom0 without breaking restore on any older Qubes release or POSIX rescue system, while opt-in `zstd`/`zstdmt` already exists in GUI and CLI.

3. **Why Fix (b) (2 `scrypt` KDFs in flight + pinned `--logN/-r/-p`) needs qualification**:
   - Verified in dom0 that `scrypt 1.3.3` supports `[--logN value] [-p value] [-r value]` and `scrypt info`, so pinning every chunk to the header's calibrated parameters *does* prevent concurrent CPU/memory load from picking weaker KDF parameters.
   - However, it is unprototyped (`bench_pipeline.py` replica did **not** pin `--logN/-r/-p`, causing `p` to drop to `p=3` on 3/7 chunks in `RESULTS.txt:55`), and running two `0.27–0.54 GiB` (or larger if `dom0_mem > 4 GiB`, since `scrypt enc` defaults to `-m 0.125`) KDFs simultaneously in dom0 without a `MemAvailable` check risks dom0 memory exhaustion during backup.

---

### Finding 3 — Updater progress `O(N^2)` lines & ~2.56M GTK updates
**Verdict: DOWNGRADED** (real `O(N^2)` bug **CONFIRMED**, but prototype patch `proposed-vmupdate-progress-lines.diff` introduces a **cross-qube update DoS crash on `nan`/`inf`** from untrusted qube stderr)

1. **Code & sanitization check**:
   - `qubes-core-admin-linux/vmupdate/update_manager.py:183-185, 226-243, 328-333` confirmed: `SimpleTerminalBar.{reset,update,set_description}` each print all `N` bars, and `feeding()` calls both `set_description` and `update` per `Status.UPDATING` event (`2 * N` lines per tick).
   - `qubes-desktop-linux-manager/qui/updater/progress_page.py:265-287` confirmed: `handle_err_line` uses only `int(float(info))` yet queues two `GLib.idle_add` callbacks and sums over all rows per line.
   - **Qube-output sanitization is unchanged**: untrusted stdout/stderr from qubes still passes through `QubeConnection._limited_lines` (`MAX_LINE_BYTES`, `MAX_OUTPUT_LINES`, `MAX_OUTPUT_BYTES`) and `ProcessResult.sanitize_output(..., single=True)` (`vmupdate/qube_connection.py:333-415`), plus `ProgressPage._sanitize_line()` ANSI stripping in the GUI (`progress_page.py:266`).

2. **CRITICAL REGRESSION in `proposed-vmupdate-progress-lines.diff` — Cross-qube DoS crash in dom0 on `nan`/`inf` (LIVE REPRODUCED)**:
   - In `vmupdate/qube_connection.py:341-357`, `_collect_stderr` parses untrusted stderr lines from the qube with:
     ```python
     try:
         progress = float(line)
     except ValueError:
         try:
             progress = float(line.split()[-1])
     ```
     In Python, `float("nan")`, `float("inf")`, and `float("-inf")` **succeed** (even an ordinary error message on stderr whose last whitespace-separated word is `nan` or `inf` parses as `NaN`/`Inf`!) and enqueue `StatusInfo.updating(self.qube, progress)` to the main dom0 `qubes-vm-update` process.
   - **Unpatched behaviour**: `SimpleTerminalBar.__str__()` formats `str(self.progress)` (`"nan"`) without crashing `qubes-vm-update`, and `qui/updater/progress_page.py:271,280` catches `ValueError` on `int(float("nan"))` and keeps updating all other qubes.
   - **Patched behaviour (`proposed-vmupdate-progress-lines.diff` line +255)**:
     `state = (self.desc, None if self.progress is None else int(self.progress))` runs inside `MultipleUpdateMultipleProgressBar.feeding()` in dom0 with no `math.isfinite()` guard!
   - **Live reproduction output**:
     ```text
     UNPATCHED NaN OK
     PATCHED NaN CRASHED: ValueError cannot convert float NaN to integer
     PATCHED Inf CRASHED: OverflowError cannot convert float infinity to integer
     ```
     A single compromised qube emitting `nan\n` on stderr crashes the dom0 `feeding()` loop and aborts the entire multi-qube update batch. Fix: guard with `math.isfinite(self.progress)` in `_print_if_changed()` (and reject `not math.isfinite(progress) or not (0.0 <= progress <= 100.0)` in `QubeConnection._collect_stderr`).

3. **User-visible output, dead code & benchmark scaling corrections**:
   - **User-visible output**:
     - **GUI (`qui-updater`)**: Every distinct `(qube, integer_percent)` and `done` status transition is identical (floating-point accumulation `p += (v - prev)` tested across 750,000 random 2-decimal monotone sequences: 0 integer-boundary or `100.0` mismatches).
     - **CLI `qubes-vm-update` (default `tqdm` mode) when updating `dom0`**: Outer `qubes-vm-update` runs `sudo qubes-dom0-update -y --just-print-progress` (`update_manager.py:486-487`), which runs nested `qubes-vm-update --just-print-progress` (`qubes-dom0-update:361, 489`). Because the inner `SimpleTerminalBar` now emits only on whole-percent crossings, outer `tqdm` for `dom0` steps in `1%` increments instead of `0.01%` increments (cosmetic, minor).
     - **Direct `--just-print-progress` stderr**: Emits only changed bars at whole-percent transitions instead of repeating all `N` bars at `0.01%` ticks.
   - **Dead code & stale test mocks**: `TerminalMultiBar` (`update_manager.py:175-185`) becomes completely unused dead code, while all 7 test functions in `vmupdate/tests/test_vmupdate.py` (`:56, 287, 378, 515, 672, 717, 776`) still carry `@patch("vmupdate.update_manager.TerminalMultiBar.print")`, leaking unmocked lines to `stderr` during `pytest` (`45 passed` verified when `dom0-updates/` is present).
   - **Benchmark scaling**: `10,000` ticks/qube across all 8 qubes (`1,280,192` lines, `30.4 s` GUI CPU) is the theoretical maximum of `round(_percent, 2)` (`0.00..100.00` in `0.01` steps). Typical updates emit fewer distinct ticks (hundreds to low thousands), so typical desktop savings are a few seconds of dom0 GUI freeze rather than 30 s, though large multi-template `dnf5` updates can approach this ceiling.

---

### Finding 4 — Backup buffering in `qubesd` (`StreamWriter`) & dom0 `/tmp` tmpfs (`Queue(10)`)
**Verdict: CONFIRMED-WITH-CORRECTIONS**

1. **Code, live lab evidence & 1.5× retraction check**:
   - `qubes/backup.py:1017` (`stream_out.write(buf)` without `await stream_out.drain()`), `:842` (`tempfile.mkdtemp()` in `/tmp`), `:916` (`asyncio.Queue(10)`).
   - Live `dom0` verification confirmed `/tmp` is `tmpfs` (`2.0G`) and `qubesd.service` has `PrivateTmp=no`. Upstream can stage up to `10 (queued) + 1 (sending) + 1 (writing) = 12 × 100 MiB = 1,200 MiB (1.17 GiB)` in `/tmp` tmpfs plus up to `100 MiB` in `qubesd`'s pipe buffer.
   - **Retraction verification**: The retraction of the interim `"1.5x faster"` `scrypt` overlap result is **accurately and transparently reflected** in `maintenance.md:45-50`, `maintenance.md:269-271`, and `RESULTS.txt:48-60`. Inspection of `bench_pipeline.py:217-226` (`split_and_send_prespawn`) confirms why the early replica saw a 1.5× gain: `await cur.stdin.drain()` after a single `400 KiB` write returned immediately (buffered in pipe/transport before `cur` finished KDF), accidentally running **two** KDFs in parallel. With `consumed_threshold = 16 MiB + 1 MiB + 400 KiB` (`bench_real_split.py`), at most one KDF runs (`max_sum_scrypt_rss = 0.50-0.51 GiB`) and wall times match upstream within noise (`27.1 vs 27.3 s`, `25.5 vs 23.8 s`, `38.5 vs 40.2 s`, `13.7 vs 14.9 s`).
   - Format, chunk sizes, filenames, passphrase format, and per-chunk `scrypt` authentication are unchanged (`18 OK` unit tests + identical restored SHA-256).

2. **Corrections & defects in `proposed-backup-bounded-buffer.diff`**:
   - **Correction 1 — Arithmetic overstatement on RAM reduction (`1.2 GiB` claimed at `maintenance.md:273`)**:
     `SEND_QUEUE_LENGTH = 2` still permits up to `2 (queued) + 1 (in SendWorker) + 1 (being written) = 4 × 100 MiB = 400 MiB` in `/tmp` tmpfs (plus `16 MiB` in `qubesd`). Thus `/tmp` tmpfs usage drops from `1,200 MiB` to `400 MiB` (**`800 MiB = 0.78 GiB` saved**), and `qubesd` buffer drops by `~84–165 MiB`, totaling **`~0.86–0.95 GiB`** less dom0 RAM pressure, not `1.2 GiB`. Also in `lab-evidence/sample-slow.log`, `qubesd` RSS *before* the slow run was `101,868 KiB` (`101.9 MB`, carried over from earlier runs), not `59.8 MB` (`sample-gzip.log` start), so the slow-run RSS delta was `+146.4 MB` (`+143 MiB`).
   - **Correction 2 — Wasted speculative `scrypt` KDF on ~82.6% of volumes (LIVE REPRODUCED)**:
     Whenever any stream/volume's final chunk has between `17.39 MiB` (`consumed_threshold`) and `100 MiB` (~82.6% of volumes >17.4 MiB), `start_next()` spawns `scrypt enc` for chunk `i+1`. That process immediately burns **3.5–5 s of 100% dom0 CPU and 0.27–0.54 GiB RAM** deriving an unused key until EOF triggers `_discard_scrypt()` to `SIGKILL` it. Live `check_split.py` output confirms:
     ```text
     # upstream:
     size=  3145727 chunks=['private.img.000.enc'] content_ok=True stray_files=[] scrypt_started=1
     # patched:
     size=  3145727 chunks=['private.img.000.enc'] content_ok=True stray_files=[] scrypt_started=2
     ```
     Across a 25-qube backup (~40 volumes), this wastes ~2 minutes of dom0 CPU (and explains why `1100M libs tar` — compressed to `345 MiB` gzip / `327 MiB` zstd, leaving a `27–45 MiB` 4th chunk — ran 1.2–1.7 s *slower* in `bench_real_split.py`). Since 1-KDF prestart yields ~0% speedup anyway, dropping `start_next` and keeping only `set_write_buffer_limits(16 MiB)` + `await drain()` + `Queue(2)` (or staging in `/var/tmp` on disk) is strictly cleaner and faster.
   - **Correction 3 — Slightly weaker KDF parameters possible under concurrent load**:
     Because `proposed-backup-bounded-buffer.diff` does not pin `--logN/-r/-p`, `start_next()` runs `scrypt`'s calibration benchmark while chunk `i`'s compressor, `scrypt` AES/HMAC, and `SendWorker` contend for CPU/memory bandwidth. In the author's own `RESULTS.txt:55`, `prespawn-bounded` calibrated `p=3` (25% lower work factor than `p=4`) on **2/7 chunks vs 1/7 upstream**.
   - **Correction 4 — `asyncio.CancelledError` & PTY leak in `_discard_scrypt` (`backup.py+649-661`)**:
     `except Exception:` in `_discard_scrypt` does **not** catch `asyncio.CancelledError` (`BaseException` in Python 3.8+). If `SendWorker` or `target_vm` fails and `_cancel_on_error` cancels `inner_archive_task` while `_discard_scrypt` is awaiting `scrypt_future`, `scrypt.kill()` and `os.unlink(chunkfile)` are bypassed, leaking an orphaned `scrypt` process in dom0. Also `scrypt.pty` is never explicitly `.close()`d (unlike `restore.py:1245`).

---

### Finding 5 — `qubes-update-check` 5 min after boot in every qube/disposable & proposed dom0 `qubes-update-check=0` suppression
**Verdict: DOWNGRADED** (`DispVM)` bug & real-hardware cost **CONFIRMED**; impact list **partially false (`sys-net`)**; proposed dom0 suppression **creates a 1-bit cross-qube covert channel (Brief Invariants 1 & 2)** and **can disable `2d` update checks permanently on long-lived qubes after a stale flag is cleared**)

1. **Confirmation of `DispVM)` dead branch & real-hardware disposable cost**:
   - `qubes-core-admin/qubes/ext/r3compatibility.py:49-57` writes `/qubes-vm-type` as `TemplateVM`, `ProxyVM`, `NetVM`, or `AppVM` — **never `DispVM`**.
   - `qubes-core-agent-linux/init/functions:50-52` defines `qubes_vm_type() { qubesdb-read /qubes-vm-type; }` (whereas `is_dispvm()` at `:75` reads `/type`, which *is* `DispVM`).
   - Thus `case $vm_type in ... DispVM) :;;` in `vm-systemd/qubes-sysinit.sh:31-37` is unreachable for every disposable (including `NetVM`/`ProxyVM`-typed disposable service qubes, which match `NetVM)`/`ProxyVM)` and also enable `qubes-update-check`).
   - Independently verified on real hardware `disp4869`:
     ```text
     /qubes-vm-type = AppVM, /type = DispVM, /qubes-vm-persistence = none
     CPUUsageNSec=3231071000 (3.23 s), MemoryPeak=294219776 (294.2 MB), ExecMainStatus=0
     ```

2. **Correction 1 — `sys-net` (and `sys-usb`) already have `qubes-update-check` disabled by default**:
   - `maintenance.md:339` states: *"This includes sys-net, sys-firewall, whonix, AppVMs and disposables."*
   - In `qubes-mgmt-salt-dom0-virtual-machines/qvm/sys-net.sls:54` and `qvm/sys-usb.sls:71`, Salt explicitly disables `qubes-update-check` (and `meminfo-writer` on `sys-net`). Verified live in lab `dom0`:
     ```text
     sys-net: service.qubes-update-check = "" (disabled)
     sys-usb: service.qubes-update-check = "" (disabled)
     ```
     (While `sys-firewall`, `sys-whonix`, `personal`, `work`, `default-dvm` leave it unset/enabled.) Also, airgapped qubes (`vault`, `netvm=none`) have no network or `updates-proxy-setup`, so `dnf check-update` fails fast without downloading repo metadata.

3. **Security Regression 2 — New 1-bit cross-qube covert channel across security domains (violates Brief Invariants 1 & 2)**:
   - Default qrexec policy (`qubes-core-admin/qubes-rpc-policy/90-default.policy:45`) allows `qubes.NotifyUpdates * @anyvm dom0 allow`.
   - Under `qubes/api/misc.py:157-170`, any compromised networked AppVM (`untrusted`) can invoke `qrexec-client-vm dom0 qubes.NotifyUpdates` with payload `1` at a chosen moment, setting `updates-available = True` on its `TemplateVM`.
   - Today, child qubes cannot read `TemplateVM.features['updates-available']`. Under Finding 5's proposal, dom0 writes `/qubes-service/qubes-update-check = 0` into the QubesDB of **every** newly started child qube based on that template — including airgapped `netvm=none` qubes (`vault`) and offline disposables — creating a sticky 1-bit cross-qube covert signaling channel from online AppVMs into offline AppVMs/disposables sharing a template, directly violating Brief Invariants 1 (*"no new cross-qube channel"*) and 2 (*"nothing that creates a new timing channel between qubes"*).

4. **Security / Notification Availability Edge Cases (stale flag, standalones, disposables)**:
   - **Standalones & TemplateVMs**: Both have `vm.updateable == True` and no template; unaffected (they still run their own checks).
   - **Disposables**: Walking `get_active_template()` up to the *nearest updateable template* (matching `api/misc.py:145-153`) properly handles `DispVM -> AppVM dvm-template -> TemplateVM` as well as `StandaloneVM`-backed `DispVM`s.
   - **Stale `updates-available` flag on long-running qubes CAN hide future security updates**:
     - `qubes-sysinit.sh` reads `/qubes-service/qubes-update-check` **only once at qube boot** to create/delete `/run/qubes-service/qubes-update-check`, which gates `qubes-update-check.timer` (`ConditionPathExists=`). Thus any qube booted while `updates-available=True` has **both** its `5min` boot check and its **`OnUnitActiveSec=2d` periodic timer permanently disabled for its entire uptime**.
     - During a normal package-installing template update, un-restarted AppVMs get `storage.outdated_volumes != []` (so `api/misc.py:167` ignores them anyway) and restarted AppVMs boot after `updates-available` is cleared.
     - **However**, if `updates-available=True` was **stale** (e.g., restored from backup `qubes.xml`, set spuriously by a compromised AppVM calling `NotifyUpdates 1`, or cleared via `qvm-features <tpl> updates-available ''` without committing a new template root volume), long-running qubes (`sys-firewall`, `sys-whonix`, long-lived `work` qubes across suspend/resume) have `outdated_volumes == []` yet will **never run `OnUnitActiveSec=2d` update checks** until rebooted — delaying/hiding subsequent security updates if no new AppVM is started from that template.
   - **UI timestamp**: `qui/updater/intro_page.py:350, 364` displays `last-updates-check` in the GUI updater's "Last checked" column, which freezes while `updates-available` is set.
   - *Safer guest-side note*: Fixing `qubes-sysinit.sh` in-guest so ephemeral disposables (`/qubes-vm-persistence = none` and no explicit `/qubes-service/qubes-update-check` entry) honour the original `DispVM)` intent avoids any dom0 cross-qube state leak (Brief Invariant 3), though as the author noted, whether disposables should check at all is a maintainer policy decision.

---

### Finding 6 — Restore decrypts one chunk at a time (`restore.py:1584`)
**Verdict: CONFIRMED-WITH-CORRECTIONS**

1. **Code, numbers & authentication-before-use check**:
   - `qubes-core-admin-client/qubesadmin/backup/restore.py:1584` calls `self._verify_and_decrypt(filename)` (`:1212-1256`) synchronously per `.enc` chunk before `to_extract.put(os.path.join(self.tmpdir, filename))` (`:1587`).
   - Lab (`20.5–21.8 s` for 6 chunks) and microbenchmark (`24.0 s -> 14.4 s` for 2 in parallel) numbers are internally consistent.
   - **Authentication before use**: Tarsnap `scrypt dec` streams decrypted bytes to `fulloutput` and verifies the trailing 32-byte HMAC-SHA256 tag only at EOF before exiting `0`. Keeping file-based `scrypt dec fullname fulloutput`, waiting for `p.returncode == 0` (unlinking `fulloutput` on non-zero exit), and pushing to `to_extract` strictly in chunk order preserves **100% authentication before `extract_proc` (`tar`/decompressor) ever reads a byte**. (Must **never** pipe `scrypt dec` stdout into `tar`, and on chunk `k` failure must also kill/unlink any in-flight chunk `k+1` output.)

2. **Corrections**:
   - **Source-vs-restore dom0 RAM mismatch**: `maintenance.md:383-384` assumes KDF memory is `"≤0.125 × the source dom0's RAM"`, but a backup created on a machine with larger `dom0_mem` (or on another host) can have per-chunk KDF memory (`128 * r * 2**logN`, e.g. `0.5–2.0 GiB`) that is a large fraction of the *destination* 4 GiB dom0's `MemAvailable` (`scrypt dec` allows up to `-m 0.5` = 50% of available RAM for a single process). `restore.py` does not currently read `logN, r` before spawning `scrypt dec`; a safe implementation must inspect bytes `7..15` of the `.enc` header (or `scrypt info`) and verify `MemAvailable > 2 * (128 * r * (1 << logN)) + headroom`.
   - **Disk staging reserve (`restore.py:1066-1078`)**: `qfile-dom0-unpacker -w 500M` / `tar` checkpoint leaves only `500 MiB` free in `self.tmpdir` *"for decryption of a previous chunk"*; two concurrent `100 MiB` decrypted chunks plus one being extracted uses `300 MiB` of that `500 MiB` reserve.

---

### Finding 7 — Sparse-map scan in Python (`qubes/tarwriter.py:84-122`)
**Verdict: CONFIRMED**

- `qubes/tarwriter.py:84-122` slices and compares every 512-byte block in Python (`BUF_SIZE = 409600`, 800 iterations per buffer), called synchronously at `:179` (`sparse_map = list(get_sparse_map(input_file))`) before tar output starts.
- `proposed-tarwriter-fastzero.diff` (+9 lines) checks `if buf_len == BUF_SIZE and buf == zero_buf:` (one C-level `memcmp` per all-zero 400 KiB buffer).
- Independently verified on AWS (`taskset -c 0`):
  - `qubes.tests.tarwriter`: `Ran 12 tests in 0.525s — OK`.
  - Edge-case equivalence verified bit-for-bit on empty input, exact `409600`-byte zero buffer, `409600 + 123` short trailing zero tail (preserved as data, matching upstream's `len < 512 != 512` semantics), `819200 + 1`, and `512B data + 409600B zero + 17B zero`.
  - 256 MiB sparse image with `/usr/bin/python3` extents: `0.52 s/GiB -> 0.14 s/GiB` (3.7× faster, 20 extents `IDENTICAL`).
- No security property, output format, or trust boundary changes; impact (`~1–2%` of backup, ~4.5 s saved per 20 GiB mostly-empty volume) is honest and uninflated.

---

### Verification of "Checked, no problem found (or minor)" (`maintenance.md:419-456`)
All cited lines independently checked against upstream sources (`qui/tray/updates.py:106` 6-hour timer + event handlers; `vmupdate/utils.py:32-50` event-driven `wait_for_domain_shutdown`; `vmupdate/qube_connection.py:139-173` `gztar` transfer; `qubes-dom0-update:310-319` rpmdb tar and `:428` `pidof` 0.5 s loop; `backup.py:608-620` 1 Hz progress throttle; `restore.py:1066-1069` `-w 500M` retrieval run-ahead). All accurate.
