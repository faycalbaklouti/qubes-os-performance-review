# Final review of implemented commits: maintenance + dom0-desktop

Verifier: `anthropic/claude-fable-5-2` (hostile review), 2026-12-08.
Reports reviewed: `notes/impl-maintenance.md`, `notes/impl-dom0-desktop.md`. Design reviews:
`notes/verify-maintenance-*.md`, `notes/verify-dom0-desktop-*.md`.

Scope and evidence tier: source reading plus unit tests with mock objects on the AWS host. The lab was
**not** used. Every test run was wrapped in
`systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0` with `timeout`, loops bounded.
My scripts and raw logs: `verify-impl-md-fable/` (`prepost.sh`, `extra.sh`, `extra-c.sh`,
`rebase-dlm*.sh`, `bench-tw.sh`, `*.log`). I used my own scratch clones and removed them; the
implementer's clones were only read.

## Verdicts

| # | Commit | Repo | Test on parent -> on commit (re-run by me) | Verdict |
|---|---|---|---|---|
| 1 | `93840cc` qvm-template `rpm2archive -n` | core-admin-client | 7 failures -> 145 OK (2 skipped) | **ship as draft PR** |
| 2 | `0aa8b8e` tarwriter zero buffer | core-admin | 1 failure (`3200 != 800`) -> 15 OK | **ship as draft PR** |
| 3 | `38be572` vmupdate finite progress | core-admin-linux | 3 failed, 45 passed -> 48 passed | **ship as draft PR** |
| 4 | `cd5dd0a` vmupdate print changed bar | core-admin-linux | 1 failed (`14436 <= 1212`) -> 49 passed | **ship as draft PR**, same PR as #3 and after it |
| 5 | `8cbbf07` qui-updater non-finite | desktop-linux-manager | 1 failed (`OverflowError`) -> 89 passed | **ship as draft PR** |
| 6 | `be7b8c3` disk space: new qubes | desktop-linux-manager | 1 failed (`TypeError`) -> 1 passed | **ship as draft PR** (note A) |
| 7 | `9ee965d` disk space: survive failed refresh | desktop-linux-manager | 1 failed (`QubesDaemonCommunicationError`) -> 2 passed | **ship as draft PR** |
| 8 | `771b68a` disk space: one call per pool | desktop-linux-manager | 1 failed (3 calls per pool) -> 3 passed | **ship as draft PR** |
| 9 | `4aef464` qui-domains tooltip | desktop-linux-manager | 1 failed, 38 passed -> 39 passed | **fix first: rebase** (correction 1), then draft PR |
| 10 | `1e5b4b3` power state from `admin.vm.List` | core-admin-client | 1 failed (extra `CurrentState`) -> 68 passed | **ship as draft PR** |

All ten exported patches have the same `git patch-id` as their commits, carry the
`Co-authored-by: sisyphus-dev-ai` trailer, no `Signed-off-by`, no whitespace errors
(`git show --check`), and my secret regex scan found nothing.

## Corrections

1. **`4aef464` does not apply to current upstream `main` any more.** The reports say the branches are
   based on current upstream. That is still true for core-admin-client (`9bd168a0688e`), core-admin
   (`73933dd1f5c4`) and core-admin-linux (`a2ff2c3b2864`), checked with `git ls-remote` now. But
   qubes-desktop-linux-manager `main` moved from `61f1abe` to `969aa382ccab` (16 commits). Result of
   `git am --3way` on `969aa38` (`rebase-dlm.log`):

   ```
   APPLIES  dom0-desktop-0001-Disk-space-widget-check-qubes-created-afte
   APPLIES  dom0-desktop-0002-Disk-space-widget-keep-checking-after-a-fa
   APPLIES  dom0-desktop-0003-Disk-space-widget-read-the-usage-of-each-p
   CONFLICT dom0-desktop-0004-qui-domains-read-the-disk-usage-of-a-qube-: qui/tests/test_domains.py
   APPLIES  0001-qui-updater-ignore-progress-values-that-are-not-fini.pa
   141 passed   (969aa38 + the four that apply; pristine 969aa38: 137 passed)
   ```

   The conflict is in the test file only: upstream `ef4e5cf` added `local_name="dom0"` to the same
   `create()` fixture line and a new test at the same place. The `decorators.py` hunk merges cleanly
   (upstream only changed icon sizes there). With both keyword arguments and both tests kept:
   `50 passed` in `qui/tests` (`rebase-dlm2.log`). So this is a rebase, not a redesign, but the patch
   file as exported cannot be sent.

2. **`4aef464`, small robustness gap (not a blocker, worth two lines before the PR leaves draft).**
   `on_query_tooltip()` catches nothing. If qubesd does not answer when the pointer is over a row whose
   disk usage was never read, every `query-tooltip` emission makes one failed qubesd call and prints one
   traceback, and GTK emits that signal on pointer motion. Measured with the mock app
   (`extra-c.out`): 5 emissions -> 5 qubesd attempts, 5 tracebacks, no tooltip; after qubesd is back
   the next emission shows the correct tooltip. Nothing dies and nothing wrong is shown. A denied
   `admin.vm.volume.Info` is not affected (it ends as `0.00GB/0.00GB`, as upstream). Suggested:
   catch `exc.QubesException` in `on_query_tooltip()` and return `False`.

3. **`38be572`, behaviour not in the commit message.** A value above 100 is limited to 100, and 100
   ends progress parsing (`progress_finished`). Upstream kept parsing after e.g. `250`. So one stray
   stderr line that ends in a number >= 100 before the real end now freezes that qube's bar at 100 and
   later progress lines are passed on as text. The final status is not affected (it comes from the exit
   code). The implementation report says this; the commit message does not. Say it in the PR text.
   Cosmetic: `-0.0` is returned as `-0.0`.

4. **`be7b8c3`, note A: the "fails on parent" result is weak.** On the parent the test fails with
   `TypeError: DiskSpace.__init__() takes 1 positional argument but 3 were given`, which any test that
   uses the new constructor would do. The report says so. I added a mutation check: with the
   `domain-add` event removed from the test, the test fails on the commit with
   `assert [] == ['new-qube']` (`extra.log`, b). So the test does depend on the dispatcher. No test
   covers `main()`; the kept `app` reference is verified by reading only.

5. **`0aa8b8e`, test style.** `test_022` counts blocks by patching the name `range` in the module.
   It works, but it tests an implementation detail and a maintainer may ask for another form. My
   re-measurement, 256 MiB sparse file, one core: 0.109 s -> 0.033 s CPU (report: 0.072 -> 0.030;
   same direction, the host was busy).

6. **`cd5dd0a` must not be merged without `38be572`.** Alone it does not crash (the `isfinite` guard
   works: `update(nan)`, `update(inf)` raise nothing), but it would print `vm1 updating nan`
   (`extra.log`, d). With `38be572` no non-finite value can reach a bar: `_parse_progress()` is the
   only place in `vmupdate/` outside the agent that turns text into a progress number.

## Design-review corrections: applied?

| Required by the design reviews | Where | Applied |
|---|---|---|
| `Requires: rpm >= 4.17` | `rpm_spec/qubes-core-admin-client.spec.in:30-31` | yes |
| `-n` and dropping tar's `z` in the same commit, both pipelines | `qvm_template.py:846,851`, `qvm_template_postprocess.py:105,110`; no other `rpm2archive` use in the tree | yes |
| finite check before any `int()` | `38be572` (`math.isfinite` in `_parse_progress`) is the parent of `cd5dd0a`, the only commit that adds `int(self.progress)`, itself behind `math.isfinite` | yes |
| remove dead `TerminalMultiBar` and the 7 test mocks | `cd5dd0a`; no reference left in the repo | yes |
| qui-disk-space keeps the app reference | `main()` holds `app` until the loop ends, then `del app` | yes (read only) |
| survives `QubesDaemonCommunicationError` | `refresh_icon()` wraps `check_disk_usage()`, always returns `True`; test re-run | yes |
| fill power state only when the cache is `None` | `app.py:128`; mutation to unconditional overwrite makes `test_014` (`'Running' != 'Halting'`) and `test_050` fail (`extra.log`, a) | yes |

## Security-relevant behaviour

- **Signature check before extraction (qvm-template): unchanged.** The commit touches two `Popen`
  argument lists, the spec and tests. `verify_rpm()` and its three call sites
  (`qvm_template.py:1074,1101,1160`) and the order "verify, then `extract_rpm()`" (`:1286`) are not in
  the diff. Not re-run by me: the behaviour of `rpm2archive -n` on the dom0's rpm 4.20 (design review
  did that; the test here ran the real tools with rpm 4.18.2).
- **Qube progress output: still sanitized.** `sanitize_output()` and `_limited_lines()` run before
  `_parse_progress()` as before (`qube_connection.py:337-338`). Bounded fuzz, 20,000 lines: every
  result is `None` or a finite float in 0-100; for well-formed `0.00`-`100.00` the result equals the
  old code in all 10,000 cases. Lines that are refused go the same way as any text line did before.
  The printed bar lines still contain only the qube name, a fixed status word and a number.
- **Disk usage never cached across ticks.** `Pool.usage_details` and `Volume.usage/size` call qubesd
  each time; the test changes the pool and volume replies between two ticks with the client cache on
  and the second tick warns about both.
- **Event-maintained power states never overwritten.** See the mutation check above. The fill is also
  skipped when the cache is off. The list reply is requested synchronously, so it is never older than
  an event already handled.
- **tarwriter output identical.** My own comparison, parent function against commit function:
  150 random files (85 with at least one all-zero buffer), 0 different sparse maps; short reads
  (1000 bytes per call) also identical.

No commit changes qubesd, policy, or what dom0 accepts from a qube, except `38be572` and `8cbbf07`,
which only refuse more.

## Not verified by me

- Lab numbers in both reports (call counts in the live dom0, tooltip comparison): not re-run, as
  instructed.
- Real pointer hover in GTK, the release4.3 statements, pylint/black/mypy results, and the benchmarks
  other than tarwriter: not re-run.
- Float accumulation check for `cd5dd0a` was one trace only (10,000 steps of 0.01: 102 lines, last
  two `updating 100.00000000001425`, `done success`); the 1,500-trace comparison is the implementer's.
