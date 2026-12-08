# impl-vm-idle: verified fixes for three idle-waste findings

Implementer: anthropic/claude-opus-5-5, 2026-12-08. Inputs: `notes/vm-idle.md` (review),
`notes/verify-vm-idle-fable.md` and `notes/verify-vm-idle-gemini.md` (verifiers, binding).
Work tree: `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/` (branch `perf/vm-idle` in each repo clone).
All branches are based on the current upstream `main` (checked with `git ls-remote` on 2026-12-08; unchanged since the
`src/` clones): qubes-linux-utils `caf6beb0f4a5`, qubes-core-qrexec `af105736920a`, qubes-core-agent-linux
`573c5c057134`. Nothing was pushed, no PR or issue was opened, nobody was contacted.

## Changelog

- **v2 (after coordinator review).** A performance fix must not change behaviour.
  - qubes-core-qrexec: the v1 commit "agent: do not pass main loop signal setup to child processes" was dropped. It
    set SIGTERM to the default action in the data-handling process (so SIGTERM killed it, and a root PAM wrapper died
    with exit code 143), and it started `logger` with an empty mask. Both are behaviour changes.
  - The only child-side change left is "unblock SIGTERM in the process `handle_new_process()` forks". It exists
    only to undo the SIGTERM block that the wakeup change adds, so it is folded into that commit. qrexec is now a
    single commit: `0614400` on main, `12c32b7` on release4.3. `volatile sig_atomic_t` is kept, in the same commit.
  - New check: the signal state of every child type matches upstream. Data-handling process, logger, service, PAM
    wrapper and wait-for-session child, as the test user and as root (PAM path). `SigBlk`, `SigIgn`, `SigCgt` and the
    reaction to SIGTERM are identical to upstream on main and on release4.3.
  - Committed tests: removed `test_exec_service_logger_signal_mask` and `test_exec_service_data_process_sigterm`,
    because they asserted the v1 behaviour change. Added `test_data_process_sigterm_not_blocked`. All tests now read
    the masks first and assert only after the service call has finished. A failing first draft had left the
    data-handling process waiting indefinitely for a data vchan the test never created; it had to be killed by hand.
  - Full suites rerun on main and release4.3.
  - No optional follow-up commit: see "Upstream child behaviour" in section 2.
  - All patches re-exported from my own branches, overwriting the old files. The obsolete v1 qrexec files were
    deleted. Another implementer had deleted and rebuilt
    `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch`; before
    overwriting it, I compared it with a fresh `git format-patch` of `5319c39`, and it was byte-identical. Every
    exported patch was then applied with `git am` to a fresh upstream tree: each applies, the tree matches my branch,
    and author and message are identical. Old v1 commits are kept, for reference only, on branches `old/vm-idle-v1`
    and `old/r43-check-vm-idle-v1` in my qrexec clone.
- **v1.** First version: three repos, four commits (qrexec as 2a + 2b).

## Summary

| # | What is fixed (plain English) | Repo / commit | Test before -> after | release4.3 |
|---|---|---|---|---|
| 1 | Every qube with memory balancing (and dom0) rewrites `memory/swapinfo` in xenstore 10 times a second while it uses no swap. Now it writes once, then only on real changes. | qubes-linux-utils `b085942` | new `make -C qmemman check`: 4 of 5 scenarios fail (50 writes in 50 polls) -> 0 fail (1 write) | not affected (no swapinfo code) |
| 2 | qrexec-agent no longer wakes up once a second when idle. Every process it starts keeps exactly the signal state it has today. | qubes-core-qrexec `0614400` | idle test: 5 context switches in 5 s -> 0; leak tests pass on upstream, fail with the wakeup change alone, pass with the commit | separate export `12c32b7`, tested |
| 3 | Debian GUI qubes no longer start the printer tray applet (about 18 MB of memory) when the cups service is off. | qubes-core-agent-linux `5319c39` | script: drop-in missing, applet started with cups off -> drop-in installed, not started with cups off, started with cups on | applies with `git am` |

Exported patches (re-exported in v2; sha256 prefix in brackets):

- `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo-on-every-samp.patch` (`ae5ea94f`)
- `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (`c54e3274`)
- `patches/qubes-core-qrexec/vm-idle-release4.3-0001-agent-do-not-wake-up-every-second-when-idle.patch`
  (`b5abd071`). Same commit rebased onto release4.3; applies there with plain `git am`. The main patch needs
  `git am -3` on release4.3 and then gives the identical tree.
- `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` (`1001fca6`)

Verification of the exports (v2): `git am` on a fresh worktree of the base; result compared with my branch.

| patch | base | result |
|---|---|---|
| linux-utils 0001 | main `caf6beb0f4a5` | applies; tree identical to `perf/vm-idle`; author and message identical |
| qrexec 0001 | main `af105736920a` | same |
| qrexec release4.3-0001 | release4.3 `205db68abd6d` | same, against `r43-check/vm-idle` |
| core-agent 0001 | main `573c5c057134` | same |
| core-agent 0001 | release4.3 `e1cf5585c031` | same, against `r43-check/vm-idle` |

Commits use the required author, end with the `Co-authored-by: sisyphus-dev-ai` trailer and have no Signed-off-by.
A regex secret scan of all exported patches found nothing.

Evidence tiers used below: **unit/harness test** (deterministic, AWS host), **lab** (nested Qubes 4.3.2 on AWS,
counts only), **RH** (read-only observation of this real-hardware qube `disp4869`). No patched binary was run on real
hardware, and no patched qrexec-agent ran inside a Xen qube.

---

## 1. qubes-linux-utils: `memory/swapinfo` rewritten on every sample (main only)

Unchanged in v2 (patch re-exported and re-verified).

**Diff** (`qmemman/meminfo-writer.c`, 2 lines): `long prev_used_swap = -1; /* nothing reported yet */` and
`|| prev_used_swap < 0` instead of `|| prev_used_swap == 0`. The value 0 meant both "nothing reported yet" and
"no swap in use", so with no swap the report condition was true on every 100 ms sample. With -1 the first sample is
still reported, and later samples are reported when the change exceeds the same 30 MB threshold as before.
`prev_used_swap` is only assigned inside `if (used_swap >= 0)`, so the sentinel cannot come back.

**Test added in the same commit** (upstream layout: `make -C qmemman check`, like `make -C qrexec-lib check`; also
wired into `.gitlab-ci.yml`, with `xen-devel` added for `xenstore.h`; the GitLab CI change itself was not run).
`qmemman/meminfo-writer-test.c` includes the unmodified `meminfo-writer.c` after all system headers, so only the
writer's own calls to `open`, `pread`, `usleep`, `fork`, `xs_domain_open` and `xs_write` are redirected. It runs the real
main loop (dom0 argument form `30000 100000`) against simulated `/proc/meminfo` and balloon values and records every
xenstore write with its poll number and value. Each scenario runs in its own process, so the writer starts from its
real initial state (the bug is in an initializer). Five scenarios; the expected writes are exact lists.

Before (upstream `main` source with the new test; plain `make` flags `-Wall -Wextra -Werror -O3`):

```
FAIL: no swap in use: 50 polls, 1 meminfo + 50 swapinfo writes (expected 1 + 1)
FAIL: swap used, then freed: 30 polls, 1 meminfo + 21 swapinfo writes (expected 1 + 3)
  expected: 0:meminfo=307200 0:swapinfo=0 10:swapinfo=51200 20:swapinfo=0
PASS: swap in use from the start: 20 polls, 1 meminfo + 1 swapinfo writes
FAIL: swap change below the threshold: 30 polls, 1 meminfo + 11 swapinfo writes (expected 1 + 2)
FAIL: used memory changes: 30 polls, 2 meminfo + 30 swapinfo writes (expected 2 + 1)
4 of 5 scenarios failed
```

After:

```
PASS: no swap in use: 50 polls, 1 meminfo + 1 swapinfo writes
PASS: swap used, then freed: 30 polls, 1 meminfo + 3 swapinfo writes
PASS: swap in use from the start: 20 polls, 1 meminfo + 1 swapinfo writes
PASS: swap change below the threshold: 30 polls, 1 meminfo + 2 swapinfo writes
PASS: used memory changes: 30 polls, 2 meminfo + 1 swapinfo writes
0 of 5 scenarios failed
```

Sanitizers (`logs/mw-tests.txt`, script `scripts/run-mw-tests.sh`): the same results with gcc and with clang, both
`-Wall -Wextra -Werror -fsanitize=address,undefined`. No ASan/LSan report. UBSan reports exactly one finding, once per
scenario process, identical before and after: `meminfo-writer.c:49: runtime error: load of misaligned address ... for
type 'unsigned long long'`. That is the pre-existing type-punned key compare in `parse()` that the review already noted;
this change does not touch it (a `memcpy`-based compare would be a separate cleanup). A clang run with every other UBSan
check fatal (`-fno-sanitize=alignment -fno-sanitize-recover=all`) gives the same 4-fail / 0-fail results and no reports.
The production binary still builds with the unchanged Makefile flags (gcc and clang).

**Lab (nested, counts).** Throwaway `pb-vm-idle-1` (debian-13-xfce AppVM, qubes-utils 4.3.19, no netvm, no swap in
use); its own `qubes-meminfo-writer` stopped; dom0 (R4.3, core-admin 4.3.53) given a qube-owned empty
`memory/swapinfo` key the way core-admin `main` creates it. Binaries built on the AWS host from the two sources
(sha256 `fb17f5ed...` upstream main, `53ea268d...` fixed), each run for a 30 s window watched from dom0 with
`xenstore-watch /local/domain/<id>/memory`:

| writer | `memory/swapinfo` writes | `memory/meminfo` writes | dom0 xenstored context switches in the window (whole dom0, other sessions included, indicative only) |
|---|---|---|---|
| upstream main | **269** | 1 | 483 |
| fixed | **1** (the initial "0") | 1 | 276 |

This matches the reviewer's earlier live result (291 -> 0 in a window that started after the first write).

**Impact.** Once main ships (R4.4; tag v4.4.0 has the bug): about 10 fewer xenstore writes per second per qube with
memory balancing, and from dom0's own writer, each of which wakes xenstored in dom0. Qubes with `maxmem=0` (PCI
qubes such as sys-net and sys-usb) do not run the writer (Gemini correction).

**Security.** Qube-side writer (and dom0's own writer about dom0). Same keys, same decimal values, same threshold;
fewer writes. dom0 reads `memory/swapinfo` only on demand (`qubes/app.py` stats), with no watch, and qmemman does
not use it. A compromised qube could already write any value at any time, so dom0 sees nothing new. Verifier
corrections addressed: patch paths are now repo-relative (`a/qmemman/meminfo-writer.c`); the first write is covered
by the test and by the live window.

**Regression risk.** Low. One visible difference: before, any swap value that followed a reported 0 was reported even
below the threshold (and could then stay stale, e.g. "20480" while 40960 kB was in use, see the threshold scenario);
now swap changes follow the same 30 MB threshold as memory. Nothing in dom0 relies on per-sample rewrites.

**release4.3:** not affected. `git grep swap origin/release4.3 -- qmemman/` finds nothing (release4.3 = v4.3.20,
`252cbdb3450b`); the swapinfo code exists only on main and v4.4.0.

## 2. qubes-core-qrexec: idle wakeup, without changing any child's signal behaviour (v2)

### What changed (single commit `0614400`, "agent: do not wake up every second when idle")

- **Main loop.** The fixed 1 s `ppoll()` timeout is gone. The only time-based work in the loop is expiring incomplete
  trigger requests after `TRIGGER_CLIENT_TIMEOUT` (5 s).
  - New `trigger_clients_timeout()` returns the time left until the oldest pending trigger request expires, or NULL
    (no timeout) when there is none. When idle it does not even call `clock_gettime()`; if `clock_gettime()` fails, it
    falls back to the old 1 s.
  - SIGTERM is now blocked outside `ppoll()`, like SIGCHLD. A SIGTERM that arrives between the `terminate_requested`
    check and `ppoll()` is then delivered as soon as `ppoll()` starts, instead of waiting for an unrelated event
    (before: up to 1 s).
- **`handle_new_process()` child** (the data-handling process): right after `fork()`, unblock SIGTERM again. Nothing
  else changes: SIGCHLD stays blocked as upstream, and the SIGTERM handler inherited from the main loop stays. The
  wait-for-session child already sets an empty mask before exec (upstream code), and `logger` and services are
  descendants of the data-handling process, so they inherit upstream's mask again.
- `terminate_requested` is now `volatile sig_atomic_t`. It is written from a signal handler; this has no observable
  effect.

### Child processes: identical signal state and SIGTERM behaviour (main and release4.3)

Script `scripts/qrx-childstate.sh` with `scripts/test_vmidle_childstate.py` (not committed). For every child type it
records `SigBlk`/`SigIgn`/`SigCgt` from `/proc/<pid>/status` while the process is blocked. In separate runs it sends
SIGTERM to that one process and records whether it exits within 2 s.
- It runs twice: as the test user, and as root, where `do_exec()` takes its PAM path and the PAM wrapper process
  exists. The root run uses a private mount namespace (`sudo unshare -m`) with a bind-mounted, test-only
  `/etc/pam.d` (`qrexec`: `pam_rootok` / `pam_permit`), so the host's PAM configuration was not changed.
- Trees: upstream main, the wakeup change alone (`scripts/wakeup-only-intermediate.diff`: main-loop change without
  the child unblock), the branch, release4.3, and release4.3 with the commit.
- Logs: `logs/v2-cs-*-{user,root,childstate}.txt`.

Result: **the 32 lines (16 states + 16 SIGTERM reactions) are identical between upstream main and the branch, and
between release4.3 and release4.3 + commit** (`diff` empty; main and release4.3 upstream are also identical). The
values, the same for upstream and branch:

| child (both runs unless noted) | SigBlk | SigIgn | SigCgt | SIGTERM |
|---|---|---|---|---|
| data-handling process, waiting for the data vchan (real mask) | 0x10000 (SIGCHLD) | 0x1007 | 0x1000144c0 (SIGTERM caught) | ignored (keeps running) |
| data-handling process, in `qrexec_process_io()`'s `ppoll()` (temporary mask) | 0x0 | 0x1007 | 0x1000146c0 | ignored |
| logger (MSG_EXEC_CMDLINE and MSG_JUST_EXEC) | 0x10000 | 0x1007 | 0x0 | exits |
| service (both message types) | 0x0 | 0x7 | 0x10000 | exits |
| PAM wrapper (root run, both message types) | 0x0 | 0x7 | 0x1000046c0 (SIGTERM caught) | ignored |
| wait-for-session child | 0x0 | 0x1007 | 0x10000 | exits |

`SigIgn` 0x1000 is SIGPIPE, ignored by the agent. 0x7 (SIGHUP, SIGINT, SIGQUIT) comes from the background `nohup`
launch of the test runner, and is the same for every tree in the run.

With the wakeup change alone, exactly the leak the verifiers found shows up: data-handling process `SigBlk 0x14000`,
logger `SigBlk 0x14000` and logger no longer exits on SIGTERM, in both runs and both message types (10 differing
lines). The branch removes all of them.

### Committed tests (upstream layout, `qrexec/tests/socket/agent.py`, run through the upstream `./run-tests`)

- `TestAgent::test_no_wakeups_when_idle`: after the handshake, the agent's context switches over 5 s must be 0.
- `TestAgentExecQubesRpc::test_exec_service_sigterm_not_blocked`: SIGTERM is not blocked in the service process and in
  `logger` of a running QUBESRPC call.
- `TestAgentExecQubesRpc::test_data_process_sigterm_not_blocked`: SIGTERM is not blocked in the data-handling process
  while it waits for the data vchan, when `/proc` shows its real mask.

The two leak tests check only "SIGTERM is not blocked", which also holds on upstream. They pin the property this
commit must keep without asserting any other part of upstream's child behaviour.

Build/run: `USE_ASAN=1 xvfb-run -a ./run-tests` (clang, `-fsanitize=address,undefined`, the repo's own sanitizer mode;
the Makefiles add `-Wall -Wextra -Werror`), socket vchan from qubes-core-vchan-socket `e1da6da` built in `deps/`
(its `.pc` file carries an rpath), `PANDOC=true` because pandoc is not installed on the host (only the man page is
affected), Python venv with pytest 9.2.0, pytest-asyncio, psutil, gbulb. Wrapper: `scripts/qrx-run-tests.sh`.

| test | upstream main | wakeup change alone | branch | release4.3 | release4.3 + commit |
|---|---|---|---|---|---|
| `test_no_wakeups_when_idle` | FAIL `5 != 0 : qrexec-agent woke up while idle` | pass | pass | FAIL `5 != 0` | pass |
| `test_data_process_sigterm_not_blocked` | pass | FAIL `SIGTERM blocked in data handling process (SigBlk 0x14000)` | pass | pass | pass |
| `test_exec_service_sigterm_not_blocked` | pass | FAIL `SIGTERM blocked in logger (SigBlk 0x14000)` | pass | pass | pass |

Full upstream suite (`./run-tests` = `pytest -v qrexec/tests`, clang ASan/UBSan), compared test by test
(`logs/v2-fullsuite-*`):

| tree | result | per-test outcomes vs. its base |
|---|---|---|
| main upstream `af10573` | 399 passed, 5 failed | - (same as the v1 baseline) |
| branch `0614400` | 402 passed, 5 failed | the 404 upstream tests: identical; 3 new tests pass |
| release4.3 `205db68` | 383 passed, 5 failed | - (same as the v1 baseline) |
| release4.3 + `12c32b7` | 386 passed, 5 failed | identical; 3 new tests pass |

The same 5 tests fail everywhere (`test_service_close_stdout_stderr_early`, `TestAgentStreams::test_buffer_stdin`,
`test_close_stdin_early`, `test_close_stdout_stderr_early`, `test_exit_before_closing_streams`): this host's `/bin/sh` is
dash, whose `read` needs a variable name (`sh: 1: read: arg count`), and those test services use bash-style `read`
under `#!/bin/sh`. No sanitizer report appears in any v2 log, and re-running the branch suite with
`UBSAN_OPTIONS=halt_on_error=1` gives the same outcomes (`logs/v2-fullsuite-branch-ubsanhalt.txt`).

### Measurements (branch `0614400`, socket-vchan harness, `logs/v2-cs-branch-timing.txt`)

| check | upstream (v1 run) | branch v2 |
|---|---|---|
| idle agent context switches in 10 s | 9-10 | 0 |
| SIGTERM to an idle agent at 25 random times: max / mean latency | 3.6 / 2.3 ms | 3.4 / 2.3 ms |
| SIGTERM with a pending trigger client | 3.2 ms | 1.1 ms |
| incomplete trigger request closed after | 5.006 s | 5.006 s |
| two incomplete requests 2.5 s apart closed after | 5.504 / 5.006 s | 5.002 / 5.003 s |
| context switches in 3 s after both expired | 3 | 0 |
| `MSG_CONNECTION_TERMINATED` after the service ends | 0.7 ms | 0.6 ms |

RH, unpatched qrexec 4.3.15, read-only: main agent PID 681 had 740,009 schedule slices in 715,659 s =
**1.034 wakeups/s** (27.7 s CPU in total). Expected saving: about 1 wakeup per second per running qube. Not measured
on Xen or real hardware with the patch.

### Security argument

Qube-side only: dom0's qrexec-daemon, policy and protocol are untouched, so dom0 handling of qube data is unchanged.
The trigger-request timeout is still enforced (now exactly 5 s after accept, before 5 to 6 s), and incomplete-request
eviction is unchanged (`test_oldest_incomplete_trigger_is_dropped_at_capacity` passes). SIGTERM to the agent is still
honoured within milliseconds. Every process the agent starts has the same signal mask and dispositions as today (table
above). No new parsing, channel or privilege.

### Regression risks

- **Waiting without a timeout** relies on every event being signalled:
  - vchan data (checked before `ppoll`);
  - vchan buffer space (`libvchan_buffer_space()` requests a notification in vchan-xen);
  - the trigger socket and the fork-server sockets;
  - SIGCHLD, which is unblocked only inside `ppoll`.

  This is sound by reading, and both verifiers agree. The "vchan full" path is not exercised by any test, and
  nothing ran on Xen. Nothing else in the loop depended on the tick.
- In the main process, a SIGTERM that arrives during a blocking vchan operation is now delivered when the loop
  reaches `ppoll()`. Before, the handler only set a flag that was also checked only at the top of the loop, so in
  practice the effect is the same.
- Child processes: no change (measured above).

### Upstream child behaviour (no follow-up commit prepared)

Upstream's children have two oddities.
- **SIGTERM is ignored without exec.** The data-handling process and the root PAM wrapper inherit the main loop's
  SIGTERM handler, which only sets a flag they never read, so SIGTERM has no effect on them.
- **logger inherits two dispositions.** It starts with SIGCHLD blocked and SIGPIPE ignored.

I found no harm from either:
- `qubes-qrexec-agent.service` uses `KillMode=process`, so stopping it signals only the main process.
- Nothing in Qubes sends SIGTERM to these processes; services use SIGUSR1 on `$QREXEC_AGENT_PID`.
- During shutdown, a data-handling process ends when its service or peer ends.

No shutdown delay or other effect was demonstrated, so this does not meet the bar for a fix, and no follow-up commit
was prepared. If maintainers want consistency with qrexec-fork-server, whose data-handling processes have the default
SIGTERM action, that would be a separate behaviour change. It would need its own justification. It would also need
care for the PAM wrapper, for example forwarding SIGTERM to the child and closing the session, as util-linux `su` does.

**release4.3:** the commit cherry-picks cleanly (`12c32b7`, exported separately); the main patch needs `git am -3`
there because of a context difference in `handle_new_process()`. Tests: table above.

## 3. qubes-core-agent-linux: printer applet in every Debian GUI qube

Unchanged in v2 (patch re-exported and re-verified, see Changelog).

**Diff:** new 2-line `autostart-dropins/print-applet.desktop`:

```
[Desktop Entry]
AutostartCondition=if-exists /run/qubes-service/cups
```

Same form as the existing `org.gnome.Evolution-alarm-notify.desktop` drop-in. `/run/qubes-service/<name>` is the flag
`qubes-sysinit.sh` creates for enabled services (`cups.service.d/30_qubes.conf` uses the same flag through `/var/run`).
`qubes-session-autostart` supports `if-exists` with absolute paths.

`autostart-dropins/Makefile` installs the file as `/etc/qubes/autostart/print-applet.desktop.d/30_qubes.conf`.
- `install-common` runs that Makefile; Debian's `install-deb` and the RPM build (`install-vm`) both use it.
- Both packages already ship `etc/qubes/autostart/*` by glob, so no packaging change is needed.
- It is installed for every distribution, like all other drop-ins. Debian installs `print-applet.desktop` by default
  (qubes-core-agent Recommends system-config-printer). Fedora ships the same file in the optional
  `system-config-printer-applet` subpackage. A drop-in has no effect where the base file is absent.

**Test** (`scripts/test-print-applet-dropin.sh`, output `logs/print-applet-dropin.txt`). Steps:
- take the real `/etc/xdg/autostart/print-applet.desktop` from Debian 13's `system-config-printer_1.5.18-4_all.deb`
  (sha256 `ed0ef83d...`);
- run `make -C autostart-dropins install DESTDIR=...`;
- check the result against `debian/qubes-core-agent.install` and the RPM `%files` glob;
- evaluate the real `entry_should_be_started()` from `app-menu/qubes-session-autostart` with the AppVM arguments of
  `qubes-session`, with and without the cups flag.

| | upstream `573c5c0` | fixed `5319c39` |
|---|---|---|
| `/etc/qubes/autostart/print-applet.desktop.d/30_qubes.conf` installed, with the condition | FAIL (missing) | PASS |
| covered by Debian `qubes-core-agent.install` / RPM `%files` | - / glob exists | `etc/qubes/autostart/*` / PASS |
| applet started, cups service off | **True** | **False** |
| applet started, cups service on | True | True |

`desktop-file-validate`:
- The Debian base file passes.
- The merged entry gets one error: "contains a path /run/qubes-service/cups that is absolute, while it should be
  relative (to $XDG_CONFIG_HOME)". The validator follows GNOME's reading of `AutostartCondition`, while
  `qubes-session-autostart` explicitly accepts absolute paths.
- The existing upstream evolution drop-in produces the identical error, and the same entry with a relative path
  validates.
- The merged entry is never written to disk; only `qubes-session-autostart` reads the drop-in.

The existing `qubesagent.test_xdg` tests pass before and after.

**Lab (nested), throwaway `pb-vm-idle-1`** (debian-13-xfce 13.8, qubes-core-agent 4.3.48, system-config-printer
1.5.18-4; the drop-in was put in place with the supported bind-dirs mechanism, which runs before qubes-gui-agent):

| boot | cups service | drop-in | result |
|---|---|---|---|
| A | off (default) | no | `applet.py` running: VmRSS 39,348 kB, RssAnon 18,080 kB; cups inactive |
| B | off | yes | no applet; the other autostart entries (icon-sender, xiccd, polkit agent, gnome-keyring) and `sleep inf` at the end of `qubes-session` were running |
| C | on | yes | cups active, `lpstat -r`: "scheduler is running", `applet.py` running |

The qube was removed afterwards (`qvm-remove -f`), and nothing was left in dom0's `/tmp`.

**Printing still works when the cups service is enabled:** that is boot C. With the service off, cupsd cannot start at
all (pre-existing Qubes behaviour), so the applet had nothing to show.

One edge case (both verifiers): a user who prints to a remote CUPS server through `client.conf`, without enabling the
local service, loses the job tray icon. They can enable the `cups` service, or copy `print-applet.desktop` to
`~/.config/autostart/`, which takes priority over drop-ins.

Saving: about 18 MB of anonymous memory per Debian GUI qube with cups off (about 23 MB in qmemman's 1.3 x accounting).

**Security:** none affected; it is a tray icon, and nothing changes in dom0. `init/control-printer-icon.sh` is left
alone (its hide/show `sed` lines are not inverses, as both verifiers noted; with the drop-in its hide branch is no
longer needed).

**release4.3:** applies with `git am` (tree identical to `r43-check/vm-idle`). release4.3's `qubes-session-autostart`
already handles `AutostartCondition`, and `control-printer-icon.sh` is identical. The evolution drop-in precedent exists
only on main.

## 4. Not implemented: adaptive meminfo-writer back-off

Both verifiers downgraded it, so it is not implemented. Conditions for any future, more conservative version:
- Cap the interval at 300-400 ms (not 1 s); this keeps about 67-75 % of the idle saving.
- Derive the burst bound from `MemAvailable` (already in the bytes the writer reads), not from Free + Buffers + Cached,
  which counts Shmem/tmpfs as reclaimable; plan for 2-5 GiB/s allocation bursts and keep a reserve for qmemman's
  reaction and the donor balloon delay (100-500 ms).
- Keep dom0's writer at 100 ms (make the factor tunable).
- Run a real-hardware A/B first on a host where qubes are not at maxmem: bursts at 0.3/1/3 GiB/s, time to the first
  report and to `current_kb` rising, `pswpout`/`pgsteal` deltas (`verify-fable/vm-idle/trace/rhburst.py` records this).
- Do it after the qmemman churn fix: every balloon target change resets the back-off, which halved the saving in the
  real-hardware trace, and on memory-tight hosts every qube sits on the "nearly full" side, so the saving is 0 there.

## Reproduction

On `aws`, under `impl/vm-idle/`:
- `scripts/run-mw-tests.sh` (fix 1, all compiler/sanitizer variants) -> `logs/mw-tests.txt`.
- `scripts/qrx-childstate.sh setup` creates the five qrexec trees under `scratch/` (removed after the run). Then
  `scripts/qrx-childstate.sh run cs-upstream cs-wakeup-only cs-branch cs-r43 cs-r43-branch` writes
  `logs/v2-cs-*`. The root part needs passwordless `sudo` and uses `deps/pam.d/`.
- `scripts/qrx-v2-final.sh`: committed tests on all trees, then the full suites -> `logs/v2-*`.
- `scripts/qrx-run-tests.sh TREE [pytest args]`: the upstream `./run-tests` with `USE_ASAN=1`.
- `scripts/test-print-applet-dropin.sh` (fix 3) -> `logs/print-applet-dropin.txt`.

## Not done / limits

- No independent Fable/Gemini review of these final commits yet; the design follows both verifiers' corrections and
  the coordinator's behaviour-preservation rule.
- No patched qrexec-agent ran in a Xen qube; the "vchan full" path without a timeout is verified by reading only.
- The PAM wrapper was observed with a test-only PAM configuration (rootok/permit), not a qube's real `/etc/pam.d/qrexec`.
  The wrapper's signal state comes from qrexec code (`do_exec()` and inheritance), and it is identical across the trees
  measured.
- No real-hardware run of any patched binary; no power measurements.
- The `.gitlab-ci.yml` change in qubes-linux-utils (add `xen-devel`, run `make -C qmemman check`) was not run in GitLab.
- The qubes-core-agent-linux full `./run-tests` was not run (it needs qubes-utils libraries; the change is a data
  file); `qubesagent.test_xdg` was run.
