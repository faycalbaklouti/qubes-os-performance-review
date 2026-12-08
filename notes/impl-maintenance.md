# Implementation report: `maintenance` fixes (template install, backup sparse scan, updater progress)

Implementer: `anthropic/claude-opus-5-5`, 2026-12-08. Inputs: `notes/maintenance.md`,
`notes/verify-maintenance-fable.md`, `notes/verify-maintenance-gemini.md`, prototype diffs in
`maintenance/`. The verifier corrections were treated as binding (see "What the verifiers asked for"
under each fix).

Nothing was pushed, no PR or issue was opened, nobody was contacted. No qube was started and nothing
was changed in the lab.

## Summary

| # | Fix | Repository, branch `perf/maintenance` | Commit | Test before fix / after fix | Measured (tier) | Applies to `release4.3`? |
|---|---|---|---|---|---|---|
| 1 | Template install: `rpm2archive -n` and plain `tar` (no gzip round trip) | qubes-core-admin-client | `93840cc60df0` | 7 failures / 145 OK | extract 6.72 s -> 0.37 s, import 6.84 s -> 0.51 s on a 167 MB archive, one core (microbenchmark) | yes, cleanly (136 OK) |
| 2 | Backup sparse scan: one comparison for a whole zero buffer | qubes-core-admin (the task said core-admin-client; `tarwriter.py` lives in core-admin) | `0aa8b8e75026` | 1 failure (`3200 != 800`) / 21 OK | 2.1-2.4x less scan CPU on zero-heavy images, no change on random data (microbenchmark) | code yes; test hunk needs another anchor (verified: 14 OK) |
| 3a | Updater: accept only finite progress values (0-100) from a qube | qubes-core-admin-linux | `8f950ea99284` | 3 failures / 48 passed | robustness, no speed claim | no (older code); same bug present |
| 3b | Updater: print only the bar that changed, only on status or whole-percent change | qubes-core-admin-linux | `d79e5af39588` | 1 failure (`14436 <= 1212`) / 49 passed | 8 qubes x 10,000 steps: 1,280,192 -> 816 lines; GTK replay 31.67 s -> 0.02 s GUI CPU (microbenchmark) | no (older code); same O(N^2) design present |
| 3c | Updater GUI: no crash on `inf` progress | qubes-desktop-linux-manager | `549e2d6b6944` | 1 failure (`OverflowError`) / 89 passed (92 after the rebase onto current `main`) | robustness, no speed claim, no security impact claimed | no (older file); same code present |

Exported patches (`git format-patch origin/main..perf/maintenance`), all under
`aws:/srv/qubes-lab/runs/perf-broad-20261208/patches/`:

- `qubes-core-admin-client/0001-qvm-template-don-t-gzip-the-template-payload-only-to.patch`
- `qubes-core-admin/0001-tarwriter-check-a-whole-zero-buffer-at-once-when-bui.patch`
- `qubes-core-admin-linux/0001-vmupdate-accept-only-finite-progress-values-from-qub.patch`
- `qubes-core-admin-linux/0002-vmupdate-print-only-the-progress-bar-that-changed.patch`
- `qubes-desktop-linux-manager/0001-qui-updater-ignore-progress-values-that-are-not-fini.patch`

Work trees: `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance/<repo>` (branch
`perf/maintenance`, based on the current upstream `main`, which matched GitHub at the time:
core-admin-client `9bd168a0688e`, core-admin `73933dd1f5c4`, core-admin-linux `a2ff2c3b2864`,
desktop-linux-manager `61f1abeab488`, rebased onto `969aa382ccab` in the final round; see the
changelog). Each commit uses the requested author and ends with the
`Co-authored-by: sisyphus-dev-ai ...` trailer, without `Signed-off-by`. A secret regex scan of the
patches found nothing.

Scripts and raw logs: `impl/maintenance/tools/` (edit scripts, `*-prefix.log` = test run before the
fix, `*-postfix.log` = after, `bench_tpl.log`, `check_corrupt.log`, `check_tarwriter.log`,
`check_progress_equiv.log`, `check_cal_scenarios.log`, `check_rel43*.log`). All synthetic data was
deleted after each run.

### Not implemented (rejected or deferred, as instructed)

- **zstd as the default backup compression**: a maintainer decision. Backups made with it fail the
  default restore on R4.2/R4.1, need zstd installed by hand on R4.3 systems with
  qubes-core-admin-client older than 4.3.28 (#10489), and emergency restore media may lack zstd
  (Fable and Gemini, finding 2a; upstream issue #8211).
- **Skipping the update check in qubes whose template is already flagged**: rejected. dom0 would turn
  a flag that any qube can set (`qubes.NotifyUpdates`) into service settings of other qubes, which is
  a new cross-qube channel, and the decision would be frozen until the qube restarts (both verifiers,
  finding 5).
- **Parallel restore decryption**: rejected. The proposed memory guard would rely on scrypt parameters
  from a chunk header that is not authenticated yet (Fable showed a tampered header makes `scrypt dec
  -f` use 1 GB), so a real guard needs new parsing of untrusted data in dom0 or a behaviour change
  (finding 6).
- **Backup scrypt overlap / pre-started scrypt (prototype `proposed-backup-bounded-buffer.diff`)**:
  deferred. It wastes one key derivation per volume (about 3.5-5 s CPU and up to 0.5 GiB) on most
  volumes, leaves scrypt parameters unpinned, and its cleanup misses `asyncio.CancelledError` (both
  verifiers, finding 4). A smaller change that keeps only the bounded write buffer (`drain()`) and a
  shorter send queue was suggested by Gemini; it was not prototyped or implemented here.

### How the tests were run

On the AWS host (Ubuntu 24.04, Python 3.12.3, pytest 7.4.4, rpm 4.18.2, GNU tar 1.35, GTK 3.24 with
Xvfb), in a venv at `impl/maintenance/venv` created with `--system-site-packages`. Added to the venv
only: an editable install of my qubesadmin branch (as upstream `run-tests` does), `gbulb 0.6.6` (needed
by the GUI tests), and black 26.12.0, pylint 4.1.5, mypy 2.4.1 for the upstream lint checks. A shallow
clone of qubes-core-qrexec is in `impl/maintenance/deps/` for the GUI tests. Each "before" run applied
only the new tests to unmodified upstream code; each "after" run used the commit. Lint (black with
the upstream line length, pylint with the repository `.pylintrc`) was compared before and after: no
new messages anywhere.

No lab or real-hardware measurement was made for these fixes; all numbers below are microbenchmarks
on the AWS host (Xeon 6975P-C, fast cores) unless marked as a verifier's or the reviewer's number.

---

## Fix 1: template install without the gzip round trip (qubes-core-admin-client)

**Problem in one sentence:** installing or upgrading a template made `rpm2archive` gzip-compress the
whole template payload (several GB) on one core, only for `tar` to decompress it right away, and this
happened twice per install.

**Commit** `93840cc60df048d6078f8416fec8d32aa845562f`
"qvm-template: don't gzip the template payload only to unpack it again" (5 files, +67/-9).

**Diff summary**

- `qubesadmin/tools/qvm_template.py` `extract_rpm()`: `['rpm2archive', '-n', '-']` and
  `'tar', 'x', ...` (was `'-'` and `'xz'`), with a one-line comment why.
- `qubesadmin/tools/qvm_template_postprocess.py` `import_root_img()`: `['rpm2archive', '-n', '-']`
  and `['tar', 'xSOf', '-', '--wildcards', '*/root.img.part.*']` (was `xzSOf`).
- `rpm_spec/qubes-core-admin-client.spec.in`: `Requires: rpm >= 4.17` (with the comment
  `# rpm2archive -n`), next to the other tool dependencies of the main package. `rpmspec -q --requires`
  on the spec lists `rpm >= 4.17`. On the lab dom0 `/usr/bin/rpm2archive` belongs to
  `rpm-4.20.1-1.fc41`.
- Tests: the expected command lines of `test_010_extract_rpm_success` and `test_011_extract_rpm_fail`
  are updated; two new tests:
  - `test_012_extract_rpm_uncompressed` (mock): `rpm2archive` gets `-n` and the tar mode has no `z`.
  - `test_003_import_root_img_tar_uncompressed` (real tools): builds a real split-root.img RPM with
    `rpmbuild`, as the existing `test_001_import_root_img_tar` does, runs the real `import_root_img()`
    with a wrapper around the real `rpm2archive` that keeps a copy of its output, then checks that
    the stream is not gzip and opens as a plain tar (`tarfile.open(..., 'r:')`) containing
    `root.img.part.00`. The imported data is also checked against the original.

**Test before the fix** (new tests on unmodified upstream code):

```
FAIL: test_010_extract_rpm_success
AssertionError: [call[14 chars]', '-'], stdin=<...>] != [call[14 chars]', '-n', '-'], ...
FAIL: test_011_extract_rpm_fail (failing_call=1..4)      (same assertion, 4 subtests)
FAIL: test_012_extract_rpm_uncompressed
AssertionError: '-n' not found in ['rpm2archive', '-']
FAIL: test_003_import_root_img_tar_uncompressed
AssertionError: b'\x1f\x8b' == b'\x1f\x8b' : rpm2archive output is gzip-compressed
Ran 5 tests in 0.196s
FAILED (failures=7)
```

**After the fix:**

```
test_010_extract_rpm_success ... ok
test_011_extract_rpm_fail ... ok
test_012_extract_rpm_uncompressed ... ok
test_001_import_root_img_tar ... ok
test_003_import_root_img_tar_uncompressed ... ok
Ran 5 tests        OK
qubesadmin.tests.tools.qvm_template + qvm_template_postprocess: Ran 145 tests  OK (skipped=2)
```

The 2 skips are `test_250/251_qrexec_download_*` ("rpmcanon not installed" on the test host), the
same as upstream (143 OK, skipped=2). The whole core-admin-client suite has the same 13 failing tests
(`qvm_run`, `qvm_start_daemon`: test-environment issues) on upstream and on the branch; 892 -> 894
tests. pylint: 10.00/10 before and after.

**Measurements (microbenchmark, AWS, one core with `taskset`)** using the real `extract_rpm()` of each
tree and the exact `import_root_img()` pipeline commands. Synthetic template-shaped RPM (same layout
as `qubes-template-*`): root.img of 224 MiB with 160 MiB of real ELF library bytes and holes, sparse
tar split into 64 MiB parts, zstd payload; RPM 51.0 MB, plain archive 166,574,080 bytes
(`tools/bench_tpl.log`):

| Pipeline | Upstream | Fixed |
|---|---|---|
| `extract_rpm()` | wall 6.72 s (user 6.43 s, sys 0.28 s) | wall 0.37 s (user 0.24 s, sys 0.12 s) |
| import pipeline (`rpm2archive \| tar xSOf parts \| tar xSOf -`) | wall 6.84 s (6.39 + 0.44) | wall 0.51 s (0.33 + 0.17) |

The extracted trees are identical, and the reconstructed root.img has the same sha256 as the
original with both versions. Other numbers, for comparison: reviewer, 1.10 GB archive, multi-core
wall, 34.0 s -> 1.5 s and 36.5 s -> 2.3 s; Gemini, 64 MiB, one core, 2.39 s -> 0.12 s and
2.55 s -> 0.26 s. These are pipeline times only. End-to-end install time was not measured anywhere.
On a real install, the import is then limited by writing the root volume (about 6 GiB for
fedora-44-xfce) and the download (Fable and Gemini correction).

**Security argument**

- Verification before extraction is unchanged on every path; the diff does not touch it. Downloaded
  templates go through `rpmcanon` and then `verify_rpm()` with the repository key (`--nogpgcheck` is
  ignored for them). Cached files are verified again. Local `.rpm` files are verified unless the
  administrator passes `--nogpgcheck`, as today (Gemini correction 1). `verify_rpm()` requires
  `rpmkeys --checksig` with `_pkgverify_level all` to print exactly `-: digests signatures OK`.
- Correction to a verifier statement: `rpm2archive` does **not** check payload digests itself, with or
  without `-n` (rpm 4.18.2, `tools/check_corrupt.log`). I changed one payload byte at three offsets:
  once zstd decoding broke (rc 240 for both `rpm2archive -` and `rpm2archive -n -`); twice both exited
  0 and produced different content. `rpmkeys --checksig` reported `DIGESTS NOT OK` (rc 1) on the same
  file. So integrity rests on `verify_rpm()` before extraction, as today, and `-n` changes nothing in
  it. The window between verification and reopening the file exists today and is unchanged (Fable).
- `tar` reads the same archive members with the same filters (`--exclude=...`, `--wildcards`); only
  the gzip layer between two dom0 processes is gone. Fable checked on the lab dom0 (rpm 4.20.1,
  tar 1.35) that listings and extracted trees are identical, and that `-n` and dropping `z` must go
  together (`rpm2archive -n - | tar xz` fails). Both edits are in this one commit.
- No qube data is parsed, no trust boundary or policy changes. Invariants 1 and 2 are untouched.

**What the verifiers asked for, and where it is handled:** `Requires: rpm >= 4.17` (Fable): added.
Numbers labelled as pipeline time, not install time (both): done. `--nogpgcheck` wording (Gemini):
corrected above.

**Regression risks:** needs `rpm2archive -n`, which exists since rpm 4.17 (R4.3 dom0 has 4.20.1, R4.2
dom0 has 4.18); the new `Requires:` keeps the package off older systems. With an older rpm anyway,
`rpm2archive` would reject the option, exit non-zero, and the install would stop with an error (the
exit codes are already checked). The Debian and Arch packaging do not declare `rpm2archive` at all
today (pre-existing, not changed). An open upstream PR
("Disentangle reusable template logic from qvm-template CLI") touches the same file (Fable).

**release4.3:** `git am` applies cleanly to `origin/release4.3` (`57a4b6c6baff`); the touched test
modules give 136 OK (skipped=2) there.

---

## Fix 2: backup sparse scan, one comparison per all-zero buffer (qubes-core-admin)

**Problem in one sentence:** before a backup writes an LVM volume, `tarwriter` checks every 512-byte
block of the whole volume in Python to find its unused parts, 800 slices and comparisons per 400 KiB,
even where the volume is all zeros.

**Commit** `0aa8b8e7502616e11266b21c09c7f7c8cdcd4011`
"tarwriter: check a whole zero buffer at once when building the sparse map" (2 files, +94).

**Diff summary**

- `qubes/tarwriter.py` `get_sparse_map()` (+9 lines, the prototype as verified): if a full 400 KiB
  buffer equals a zero buffer (one C-level comparison), close an open data block at the start of the
  buffer and skip the per-block loop. Partial buffers (end of file) still use the per-block loop, so
  the quirk that the last partial block is compared together with bytes left from the previous read
  stays exactly as before.
- `qubes/tests/tarwriter.py`: three new tests.
  - `test_020_sparse_map_buffer_boundaries`: exact sparse maps for files with data and holes around
    the 400 KiB buffer boundaries and an odd-size zero tail, and the archive extracts with GNU tar to
    identical content and the same allocated blocks.
  - `test_021_sparse_map_odd_size`: exact maps for odd file sizes: a 1-byte data tail, a zero tail
    after a zero buffer, and a zero tail kept as data because of the leftover bytes.
  - `test_022_sparse_map_zero_buffers`: counts the 512-byte blocks checked one by one. For a 1.6 MB
    file with three all-zero buffers and one buffer with data, only the data buffer's 800 blocks may
    be checked. This counts the per-block loop's `range()` through a patched module name.

**Test before the fix** (new tests on unmodified upstream code): the pinning tests pass, as they
should, and the fast-path test fails:

```
FAIL: qubes.tests.tarwriter/TC_00_TarWriter/test_022_sparse_map_zero_buffers
AssertionError: 3200 != 800
Ran 15 tests in 0.517s
FAILED (failures=1)
```

**After the fix:** `qubes.tests.tarwriter`: Ran 15 tests, OK. `qubes.tests.backup` +
`qubes.tests.tarwriter`: Ran 21 tests, OK (upstream: 18 OK). black -l80 and pylint (10.00/10): no new
messages.

**Byte-identical output** (`tools/check_tarwriter.log`): I compared the upstream function, loaded from
`origin/main`, with the fixed one on 400 random files (277 of them with at least one all-zero buffer):
odd sizes, data and zero runs of 1 byte to 800 KiB around buffer boundaries. The sparse maps **and the
complete tar archives** written by `main()` (with `os.getpid` fixed, since the PID is part of the
member name) were identical in all 400 cases. Fable (300 random cases) and Gemini (edge cases) found
the same.

**Measurements (microbenchmark, AWS, one core, best of 3, CPU time):**

| Input | Upstream | Fixed |
|---|---|---|
| 256 MiB, all zero | 0.072 s | 0.030 s (2.4x) |
| 256 MiB, 32 data extents | 0.075 s | 0.035 s (2.1x) |
| 64 MiB random data (no zero buffer) | 0.015 s | 0.015 s (no change) |

Other numbers: reviewer 0.46 -> 0.15-0.22 s/GiB; Gemini 0.52 -> 0.14 s/GiB (3.7x, one core). The
impact is low, as the reviewer said: a few seconds per large, mostly empty volume, about 1-2% of a
backup.

**Security argument:** the volume content comes from a qube, and dom0 only compares it with zeros,
before and after. The output is byte-identical, nothing is parsed differently, and no trust
boundary changes.

**Regression risk:** low. The only new path runs for a full buffer that is entirely zero.

**release4.3:** the code hunk applies unchanged. The test hunk does not, only because release4.3 has
no `test_013_compress_program_failed` to anchor on. With the same tests placed without it
(`tools/check_rel43_ca.log`): 14 OK on release4.3 with the fix, and `test_022` fails with
`3200 != 800` without it.

**Side observation (not fixed, no impact demonstrated):** for an input whose size is not a multiple of
512 and which ends with data, upstream `tarwriter` does not pad the member to 512 bytes. GNU tar then
prints `tar: A lone zero block at 7`, but extracts identical content (rc 0, checked). Backup uses
`tarwriter` for block devices, whose size is a multiple of 512, and for renamed files. I did not check
whether any real backup file hits this.

---

## Fix 3a: accept only finite progress values from a qube (qubes-core-admin-linux)

**Problem in one sentence:** `qubes-vm-update` turned any number a qube printed on stderr into its
progress, including `nan`, `inf`, `-Infinity` and `1e999`, which then reached the progress bars and
the updater GUI; a line of only spaces made the stderr reader crash with `IndexError`.

This commit comes **before** the output change (3b), so no commit in the series has the crash the
verifiers found in the reviewer's prototype for 3b (`ValueError`/`OverflowError` on `nan`/`inf`).

**Commit** `8f950ea992847be04ef548958ee0904786f62adc`
"vmupdate: accept only finite progress values from qubes" (2 files, +157/-10).

**Diff summary** (`vmupdate/qube_connection.py`):

- New static method `_parse_progress(line)`. It takes the last word of the (already sanitized) line
  and `float()`s it. It returns None if the line has no words, the word is not a number, or the number
  is not finite (`math.isfinite`). Otherwise it returns the number limited to 0.0-100.0.
- `_collect_stderr()` uses it. A line that is not progress is passed on as text, as any non-number
  line already was. The old two-step `float(line)` / `float(line.split()[-1])` gave the same result
  for every numeric line; the new code also no longer fails on a whitespace-only line.
- Tests (`vmupdate/tests/test_qube_connection.py`) run a fake qube through the real path
  (`run_entrypoint()` -> `_run_command_and_actively_report_progress()` -> the `_collect_stderr` and
  `_collect_stdout` threads):
  - `test_progress_from_qube_is_finite_and_limited`: stderr `10.5, nan, inf, -Infinity, 1e999,
    "downloading -inf", -3, 42, 250, 7` gives progress `[10.5, 0.0, 42.0, 100.0]`. The non-finite
    lines, and `7` (after 100%), are passed on as text.
  - `test_text_from_qube_is_not_progress`: garbage lines (`garbage`, three spaces, `12 monkeys`,
    `1.2.3`, `0x10`, `--`, an ANSI escape) are text; `50` is progress.
  - `test_progress_from_qube_printed_for_gui`: the same misbehaving stderr goes through the real
    `MultipleUpdateMultipleProgressBar.feeding()` and `SimpleTerminalBar`, which is what
    `qubes-vm-update --just-print-progress` prints for the GUI. Every printed percentage must be
    finite and in 0-100, and the last line must be `untrusted done success`.

**Test before the fix:**

```
E   assert [10.5, nan, i...nf, -inf, ...] == [10.5, 0.0, 42.0, 100.0]
E     At index 1 diff: nan != 0.0
E   ValueError: could not convert string to float: '   '
E       IndexError: list index out of range
E   assert False   (where False = all(<genexpr>))   <- printed percents not all finite
FAILED test_qube_connection.py::test_progress_from_qube_is_finite_and_limited
FAILED test_qube_connection.py::test_text_from_qube_is_not_progress
FAILED test_qube_connection.py::test_progress_from_qube_printed_for_gui
3 failed, 7 passed
```

**After the fix:** `test_qube_connection.py` 10 passed; all vmupdate tests: 48 passed (upstream 45).
black -l80 clean, pylint messages unchanged.

**Security argument:** validation of untrusted qube output only gets stricter. The same float parsing
of the last word already ran in dom0; now non-finite results are refused and the range is limited.
Line and byte limits and `sanitize_output` are unchanged. A qube can still report any progress
between 0 and 100 for itself, as before, and nothing reaches other qubes. This is a robustness fix.
No security impact is claimed: a qube that misbehaves can always disturb its own update.

**Regression risk:** low. A well-behaving agent prints `0.00`-`100.00`, which is handled exactly as
before. A value above 100 now counts as 100 and so ends progress parsing, like 100 itself. Only a
misbehaving agent or a stray stderr line ending in a large number can trigger this.

**release4.3:** does not apply. release4.3's `_collect_stderr` is older: it uses `float(line)` only
(no last-word fallback) and `self._print("err", line)` for text. It has the same acceptance of
`nan`/`inf` (`float("nan")` succeeds), but not the whitespace `IndexError`. A manual backport is
needed; I did not make one.

---

## Fix 3b: print only the progress bar that changed (qubes-core-admin-linux)

**Problem in one sentence:** with `--just-print-progress`, which the updater GUI and qubes-dom0-update
use, every 0.01% step of any qube printed the line of every bar, twice. A run with N qubes could print
2 x N x N x 10,000 lines (1.28 million for 8 qubes), and the GUI parses each line and queues two GTK
updates for it.

**Commit** `d79e5af39588e8069782d39973581ffa2b2a2b03`
"vmupdate: print only the progress bar that changed" (2 files).

**Diff summary**

- `vmupdate/update_manager.py`: `TerminalMultiBar` and `SimpleTerminalBar.PARENT_MULTI_BAR` are
  removed. `reset()`, `update()` and `set_description()` call a new `_print()`. It prints this bar's
  line (same format, from the unchanged `__str__`) only when `(description, whole percent)` differs
  from what was last printed. The whole percent is computed only for a finite value, so `_print()`
  cannot raise even if a non-finite value ever got there (Gemini asked for this guard in addition to
  the validation in 3a). `desc` is typed `str` (callers always pass a string). The removed
  `assert PARENT_MULTI_BAR is not None` had hidden that mismatch from mypy, because mypy treated the
  rest of the method as unreachable.
- `vmupdate/tests/test_vmupdate.py`: the 7 tests that patched `TerminalMultiBar.print` no longer
  patch it. They now run the real printing, captured by pytest. New
  `test_progress_lines_grow_linearly` runs 6 qubes x 200 progress steps (0.5% each) through the real
  `feeding()`. It requires at most `6 x (200 + 2)` lines, and for each qube the first line
  `vmN updating 0.0`, one line per whole percent 0..100, and the final `vmN updating 100.0` /
  `vmN done success`.

**Test before the fix** (new tests on top of 3a):

```
E   AssertionError: assert 14436 <= (6 * (200 + 2))
E    +  where 14436 = len(['vm0 updating 0.0', 'vm1 pending None', 'vm2 pending None', ...])
FAILED vmupdate/tests/test_vmupdate.py::test_progress_lines_grow_linearly
1 failed, 48 passed
```

It also fails on plain upstream `main` (`tools/check_cal_scenarios.log`, scenario 1).

**After the fix:** all vmupdate tests 49 passed. black -l80 clean, pylint messages unchanged. mypy on
`vmupdate`: upstream has 1 error (`update_manager.py:250`, assigning `TerminalMultiBar()` to a
None-typed attribute); after the commit: "Success: no issues found in 44 source files".

**The verifiers' crash cannot come back** (`tools/check_cal_scenarios.log`, the four new tests in each
scenario):

| Scenario | Result |
|---|---|
| upstream `main` | 4 failed (nan/inf accepted, `IndexError`, non-finite printed, 14,436 lines) |
| upstream + reviewer prototype `proposed-vmupdate-progress-lines.diff` | `test_progress_from_qube_printed_for_gui` fails with `ValueError: cannot convert float NaN to integer`, the crash both verifiers found |
| upstream + 3b only (no validation) | no crash (guard), but non-finite values are printed, so the test fails |
| 3a + 3b (`perf/maintenance`) | 4 passed |

**The GUI shows the same thing** (`tools/check_progress_equiv.log`): 1500 random progress traces (1-6
qubes, steps of 0.01-2.5% and some backwards, every final status, download-only on and off, the
AdminVM `reset()`) through upstream and fixed bars. After **every** event, the per-qube state that
the GUI's `handle_err_line` logic derives (`int(float(percent))`, done status) was identical. Lines:
1,484,275 -> 77,390. The `<qube> pending None` lines and empty lines that upstream repeated for other
bars are gone; nothing reads them. Fable reached the same result on 4 traces.

**Measurements (microbenchmark, AWS)**, the reviewer's `bench_progress.py` and `bench_gui.py` pointed at
the two trees. 8 producer processes, 10,000 steps per qube (the agent's maximum, so an upper bound;
typical runs send fewer):

| | Upstream | Fixed |
|---|---|---|
| lines printed for the GUI | 1,280,192 (27.9 MB) | 816 (17 KB) |
| `feeding()` CPU in qubes-vm-update | 3.55 s | 1.46 s |
| `GLib.idle_add` calls in the GUI replay | 2,558,348 | 1,632 |
| GUI CPU, GTK3 TreeView replay under Xvfb, one core | 31.67 s | 0.02 s |

The reviewer measured 30.4 s -> 0.03 s with the prototype. Not measured in the real dom0 GUI.

**Security argument:** this changes formatting between two dom0 processes only. Untrusted qube output
is parsed in `_collect_stderr` as in 3a, with the same limits and sanitizing. Update results,
statuses and notifications are unchanged. It also removes the 2 x N amplification of every progress
line a qube sends.

**What the verifiers asked for, and where it is handled:** validation first (3a, separate earlier
commit). `math.isfinite` guard in the bar (Gemini): done. Remove the dead `TerminalMultiBar` and fix
the 7 tests that patched it (Gemini): done. The 10,000-steps benchmark is an upper bound (both): noted
above.

**Regression risks:** cosmetic. The outer `qubes-vm-update` now sees dom0's progress (from the nested
`qubes-dom0-update`) in 1% steps instead of 0.01%. The only consumers of `--just-print-progress` in
the sources are the GUI and `qubes-dom0-update`.

**release4.3:** does not apply. release4.3 has the same `TerminalMultiBar` design (every bar printed
on every `update()`/`set_description()`), but older code: no type hints, no `reset()`, no
`DOWNLOAD_ONLY`, and integer progress initialisation. A manual backport is needed; I did not make one.

---

## Fix 3c: updater GUI, no crash on `inf` progress (qubes-desktop-linux-manager)

**Problem in one sentence:** the GUI converts each progress value with `int(float(info))` and catches
only `ValueError`, so the line `<qube> updating inf`, which upstream `qubes-vm-update` printed when a
qube reported `inf`, raised `OverflowError` and ended the coroutine that reads `qubes-vm-update`'s
stderr.

**Commit** `549e2d6b6944acaae10c4f8fcf9f7f4f9f2735db`
"qui-updater: ignore progress values that are not finite numbers" (2 files, +38/-1).

**Diff summary:** `qui/updater/progress_page.py` `handle_err_line()` ignores a progress value that is
not finite and limits the others to 0-100 before `int()`. New test
`test_handle_err_line_progress_values` feeds `42.7, nan, inf, -Infinity, 1e999, garbage, 250, -3`
for one row through the real `handle_err_line` (idle callbacks run right away). Expected progress
after each line: 42, 42, 42, 42, 42, 42, 100, 0.

**Test before the fix:**

```
E   OverflowError: cannot convert float infinity to integer
FAILED qui/updater/tests/test_progress_page.py::test_handle_err_line_progress_values
1 failed, 12 passed
```

**After the fix:** `test_progress_page.py` 13 passed; all updater tests (`qui/updater/tests`)
89 passed (upstream 88). black -l88 clean, pylint messages unchanged. After the rebase onto
`969aa382ccab`: without the code change 1 failed (`OverflowError`), 91 passed; with it 92 passed.

**Security argument and claim:** no security impact is claimed (as instructed, and as Fable found
none). This is robustness only. With 3a, `qubes-vm-update` no longer prints non-finite values; this
commit keeps the GUI safe with an older `qubes-vm-update`. What the GUI did after the reader died was
only read from the code, not run: the following progress and final-status lines were not handled.

**Regression risk:** very low. Values in 0-100 are handled as before.

**release4.3:** the same `int(float(info))` with only `except ValueError` exists in release4.3's
`handle_err_line`, but the patch does not apply: the file is the older, thread-based version with
different imports, and the test file differs. A manual backport would be a few lines; I did not make
one.

---

## Cleanup and state left behind

- Deleted: all benchmark data (`impl/maintenance/bench/` is empty), the scratch worktrees, and the
  `.mypy_cache`/`.pytest_cache` directories.
- Kept for reproduction: the four work trees, `impl/maintenance/venv` (107 MB), `impl/maintenance/deps`
  (qrexec clone, 3.6 MB), and `impl/maintenance/tools` (scripts and logs).
- The editable install left an untracked `qubesadmin.egg-info/` in the core-admin-client work tree;
  it is not committed.
- Local scratch copies on `disp4869` under `/home/user/qubes-perf1/broad-review/tmp-maintenance/` were
  deleted after copying this report.

---

## Changelog

### 2026-12-08, final review round (wording only, no code change)

Final reviews: `notes/verify-impl-maintenance-dom0-desktop-fable.md` and
`notes/verify-impl-maintenance-dom0-desktop-gemini.md`. Both say: ship all five commits as draft
PRs.

- **core-admin-linux, commit messages amended.** The trees are identical to before (0 diff lines),
  and the vmupdate tests on the new commits give 49 passed.
  - `38be5723a13f` became `8f950ea99284` ("vmupdate: accept only finite progress values from
    qubes"). The message now states the behaviour change Fable found: a value above 100 is limited
    to 100, and reaching 100 ends progress parsing for that qube (upstream kept parsing). A stray
    stderr line that ends in a number of 100 or more therefore leaves that qube's bar at 100%. The
    final status is not affected, because it comes from the agent's exit code.
  - `cd5dd0a7b8a5` became `d79e5af39588` ("vmupdate: print only the progress bar that changed").
    The message now says it must not be merged without the previous commit: on its own it prints
    `<qube> updating nan`.
- **desktop-linux-manager, rebased.** Upstream `main` moved from `61f1abeab488` to `969aa382ccab`
  (16 commits). The rebase had no conflict: `8cbbf07a09d4` became `549e2d6b6944`, with the same
  added and removed lines. Results of `qui/updater/tests` on `969aa382ccab`:
  - unmodified `main`: 91 passed;
  - with only the new test: 1 failed (`OverflowError`), 91 passed;
  - with the fix: 92 passed.
- **core-admin-client and core-admin unchanged.** `93840cc60df0` and `0aa8b8e75026` stay as they
  were; their upstream `main` has not moved.
- **Patches re-exported** to `patches/<repo>/` with the same file names: 3 updated, 2 byte-identical.
  `git am` (without `--3way`) applies all of them onto a fresh `origin/main` of all four
  repositories, and the resulting trees are identical to the branches (0 diff lines).
- **PR description drafts** are in `impl/maintenance/pr-drafts/`: qvm-template, tarwriter, vmupdate
  (both commits, with the merge-order note) and qui-updater. The tarwriter draft says that
  `test_022` patches the name `range` in the module, and offers two alternatives: count the calls
  of a small helper with `mock.patch.object(..., wraps=...)`, or drop the test and keep
  `test_020`/`test_021`.
- **Left as is (cosmetic, from the final review):** `_parse_progress("-0")` returns `-0.0`. The bars
  and the GUI show it as 0.
