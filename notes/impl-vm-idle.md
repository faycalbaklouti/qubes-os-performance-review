# impl-vm-idle: verified fixes for three idle-waste findings

Implementer: anthropic/claude-opus-5-5, 2026-12-08. Inputs: `notes/vm-idle.md` (review),
`notes/verify-vm-idle-fable.md` and `notes/verify-vm-idle-gemini.md` (verifiers, binding), and Fable's review of the
final commits, `notes/verify-impl-vm-idle-fable.md`.
Work tree: `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/` (branch `perf/vm-idle` in each repo clone).
All branches are based on the current upstream `main` (checked with `git ls-remote` on 2026-12-08; unchanged since the
`src/` clones): qubes-linux-utils `caf6beb0f4a5`, qubes-core-qrexec `af105736920a`, qubes-core-agent-linux
`573c5c057134`. Nothing was pushed, no PR or issue was opened, nobody was contacted.

## Changelog

- **v3 (after Fable's review of the final commits).** Verdicts: the swapinfo commit and the printer-applet commit
  ship unchanged; the qrexec commit needed one follow-up.
  - **Finding.** SIGTERM is now blocked outside `ppoll()`, and `ppoll()` delivers a pending signal only when no file
    descriptor is ready. A main loop kept busy every iteration therefore postponed SIGTERM. Fable's flood of the
    trigger socket: no exit within 10 s on main, 2518 ms on release4.3; upstream 3.2 ms.
  - **Fix.** Fable's 9-line suggestion: the loop condition also checks `sigpending()` for SIGTERM. That is one system
    call per loop iteration, and none while idle. It was folded into the qrexec commit with `git commit --fixup` +
    `git rebase -i --autosquash`, on main and on release4.3. The commit message now explains it.
  - **New commits:** `8b65d12` (main) and `7e12797` (release4.3). Earlier commits are kept on branches only for
    reference: v1 on `old/vm-idle-v1` and `old/r43-check-vm-idle-v1`, v2 (`0614400`, `12c32b7`) on `old/vm-idle-v2`
    and `old/r43-check-vm-idle-v2`.
  - **New committed test** `test_sigterm_while_trigger_socket_is_flooded`. It fails on the v2 commit and passes after
    (numbers in section 2). `start_agent()` gained an optional `stderr` argument, because the flood makes the agent
    log one error per connection.
  - **Re-verified on the final C code:**
    - idle-wakeup test still 0;
    - child signal state still identical to upstream, as user and as root;
    - full suites on main and release4.3: per-test outcomes identical to upstream, plus 4 new tests that pass;
    - timing checks.
  - All tests now run under `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`.
  - All four patches were re-exported from my branches and verified with `git am` on fresh upstream trees. The
    swapinfo and printer-applet patch files are byte-identical to v2.
  - Section 3 now includes Fable's scope correction: the saving applies to Debian templates.
- **v2 (after coordinator review).** A performance fix must not change behaviour.
  - qubes-core-qrexec: the v1 commit "agent: do not pass main loop signal setup to child processes" was dropped. It
    set SIGTERM to the default action in the data-handling process (so SIGTERM killed it, and a root PAM wrapper died
    with exit code 143), and it started `logger` with an empty mask. Both are behaviour changes.
  - The only child-side change left is "unblock SIGTERM in the process `handle_new_process()` forks". It exists only
    to undo the SIGTERM block that the wakeup change adds, so it is folded into that commit. qrexec became a single
    commit. `volatile sig_atomic_t` is kept, in the same commit.
  - New check: the signal state of every child type matches upstream, as the test user and as root.
  - Committed tests: removed the two v1 tests that asserted the behaviour change; added
    `test_data_process_sigterm_not_blocked`. Tests read the masks first and assert only after the service call has
    finished. A failing first draft had left the data-handling process waiting indefinitely for a data vchan the test
    never created.
  - No optional follow-up commit (section 2, "Upstream child behaviour").
  - Patches re-exported. Another implementer had deleted and rebuilt the core-agent patch file; it was byte-identical
    to a fresh export of `5319c39`, and I overwrote it with my own export.
- **v1.** First version: three repos, four commits (qrexec as 2a + 2b).

## Summary

| # | What is fixed (plain English) | Repo / commit | Test before -> after | release4.3 |
|---|---|---|---|---|
| 1 | Every qube with memory balancing (and dom0) rewrites `memory/swapinfo` in xenstore 10 times a second while it uses no swap. Now it writes once, then only on real changes. | qubes-linux-utils `b085942` | new `make -C qmemman check`: 4 of 5 scenarios fail (50 writes in 50 polls) -> 0 fail (1 write) | not affected (no swapinfo code) |
| 2 | qrexec-agent no longer wakes up once a second when idle. Every process it starts keeps exactly the signal state it has today, and SIGTERM is still honoured at once under load. | qubes-core-qrexec `8b65d12` | idle test: 5 context switches in 5 s -> 0; leak tests pass on upstream, fail with the main-loop change alone, pass with the commit; flood test fails on the v2 commit, passes with the commit and on upstream | separate export `7e12797`, tested |
| 3 | Debian-based GUI qubes no longer start the printer tray applet (about 18 MB of memory) when the cups service is off. | qubes-core-agent-linux `5319c39` | script: drop-in missing, applet started with cups off -> drop-in installed, not started with cups off, started with cups on | applies with `git am` |

Exported patches (re-exported in v3; sha256 prefix in brackets):

- `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo-on-every-samp.patch` (`ae5ea94f`)
- `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (`c6ec1362`)
- `patches/qubes-core-qrexec/vm-idle-release4.3-0001-agent-do-not-wake-up-every-second-when-idle.patch`
  (`a05d69d4`). Same commit rebased onto release4.3; applies there with plain `git am`.
- `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` (`1001fca6`)

Verification of the exports (v3): `git am` on a fresh worktree of the base; result compared with my branch.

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

Unchanged since v1. Fable's final review: CONFIRMED, ship (main only).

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

**Behaviour note** (Fable asks to keep it visible upstream): swap that grows from 0 by 30 MB or less is no longer
reported. Before, the first non-zero sample was reported and could then stay stale, e.g. "20480" while 40960 kB was in
use (see the threshold scenario). Now swap changes follow the same 30 MB threshold as memory. The commit message says
so ("later changes are reported when they exceed the same threshold as before"). Nothing in dom0 relies on per-sample
rewrites.

**release4.3:** not affected. `git grep swap origin/release4.3 -- qmemman/` finds nothing (release4.3 = v4.3.20,
`252cbdb3450b`); the swapinfo code exists only on main and v4.4.0.

## 2. qubes-core-qrexec: idle wakeup, with unchanged child signal state and prompt SIGTERM (v3)

### What changed (single commit `8b65d12`, "agent: do not wake up every second when idle")

- **Main loop.** The fixed 1 s `ppoll()` timeout is gone. The only time-based work in the loop is expiring incomplete
  trigger requests after `TRIGGER_CLIENT_TIMEOUT` (5 s).
  - New `trigger_clients_timeout()` returns the time left until the oldest pending trigger request expires, or NULL
    (no timeout) when there is none. When idle it does not even call `clock_gettime()`; if `clock_gettime()` fails, it
    falls back to the old 1 s.
- **SIGTERM.**
  - It is blocked outside `ppoll()`, like SIGCHLD, so it cannot get lost between the `terminate_requested` check and
    a `ppoll()` without a timeout.
  - New in v3, Fable's suggestion: the loop condition is now
    `while (!terminate_requested && !sigterm_pending())`. `sigterm_pending()` asks `sigpending()` whether SIGTERM is
    waiting. A loop that finds a ready descriptor on every `ppoll()` therefore still ends at its next iteration,
    exactly where upstream's handler would have ended it.
  - Cost: one `rt_sigpending` call per loop iteration; none while idle, because the loop does not iterate then.
  - When the loop ends this way, `main()` returns 0 with the signal still pending, the same exit status as upstream.
- **`handle_new_process()` child** (the data-handling process): unblock SIGTERM again right after `fork()`. SIGCHLD stays
  blocked and the inherited handler stays, as upstream. The wait-for-session child already clears its mask (upstream
  code), and `logger` and services descend from the data-handling process.
- `terminate_requested` is now `volatile sig_atomic_t`.

### The flood test (new in v3)

`TestAgent::test_sigterm_while_trigger_socket_is_flooded`:
1. Start the agent with its stderr discarded.
2. Start 16 local processes that connect to the trigger socket and close the connection, in a loop. The agent's
   `listen()` backlog is 5, so extra connections wait in the kernel and refill the backlog after each `accept()`.
3. Wait (at most 5 s) until a non-blocking test connect gets `EAGAIN` (backlog full), let the flood settle for 1 s,
   and check again.
4. Send SIGTERM and require the agent to exit within 1 s, with exit status 0.

How it was tuned (`logs/v3-explore*.out`, scratch trees):
- Sending SIGTERM as soon as the backlog was first full let the v2 commit escape in 2-7 of 20 runs. Some flooders
  were still starting, so the loop sometimes went idle.
- With the 1 s settle, v2 failed 20 of 20 runs with 8, 16 and 24 flooders.
- 1 s is a wide margin for the fixed agent, which exits in milliseconds.

Results (`logs/v3-flood/`, `logs/v3c-flood/`; every run is a fresh pytest in a 4 GiB scope; v2 = previous commit
`0614400` / `12c32b7` with the new test):

| tree | runs (as user) | result |
|---|---|---|
| main, v2 commit | 20 + 10 + 5 under coverage, plus 1 build run | **35 of 36 failed** (`1.0001 not less than 1 : SIGTERM not honoured ...`); one escape after about 0.3 s |
| release4.3, v2 commit | 10 + 5, plus 1 build run | **16 of 16 failed** |
| main, upstream | 5 + 3, plus 1 build run | all passed |
| release4.3, upstream | 3, plus 1 build run | all passed |
| main, this commit | 20 + 10 + 5 under coverage, plus 1 build run | all passed; SIGTERM-to-exit 1.1-4.4 ms in 8 extra measured runs |
| main, this commit, `CPUQuota=200%` / `100%` / `50%` for the whole test | 5 / 15 / 8 | all passed |
| release4.3, this commit | 10 + 5, plus 1 build run; `CPUQuota=100%` 5 + 3 | all passed |
| main, v2 commit, `CPUQuota=100%` | 5 | passed: the test cannot detect the bug on one CPU |

The fixed agent never failed, including with all test processes limited to half a CPU. On the v2 commit the test fails
whenever the flooders can run in parallel with the agent; 1 of 52 runs of the final test escaped on this 16-vCPU host. On a single
CPU the flooders cannot refill the backlog while the agent runs, so the bug does not show; the test then passes but
proves nothing.

### Child processes: identical signal state and SIGTERM behaviour (main and release4.3)

Script `scripts/qrx-childstate.sh` with `scripts/test_vmidle_childstate.py` (not committed). For every child type it
records `SigBlk`/`SigIgn`/`SigCgt` from `/proc/<pid>/status` while the process is blocked. In separate runs it sends
SIGTERM to that one process and records whether it exits within 2 s.
- It runs twice: as the test user, and as root, where `do_exec()` takes its PAM path and the PAM wrapper exists. The
  root run uses a private mount namespace with a bind-mounted, test-only `/etc/pam.d` (`pam_rootok` / `pam_permit`).
- Trees: upstream main, the main-loop change alone (`scripts/wakeup-only-intermediate.diff`, now including
  `sigpending`), this commit, release4.3, and release4.3 with this commit.

v3 result (`logs/v3-cs-*`): **the 32 lines (16 states + 16 SIGTERM reactions) are identical between upstream main
and this commit, and between release4.3 and release4.3 + this commit.** They are also identical to the v2 run. The
values (upstream = branch):

| child (both runs unless noted) | SigBlk | SigIgn | SigCgt | SIGTERM |
|---|---|---|---|---|
| data-handling process, waiting for the data vchan (real mask) | 0x10000 (SIGCHLD) | 0x1007 | 0x1000144c0 (SIGTERM caught) | ignored (keeps running) |
| data-handling process, in `qrexec_process_io()`'s `ppoll()` (temporary mask) | 0x0 | 0x1007 | 0x1000146c0 | ignored |
| logger (MSG_EXEC_CMDLINE and MSG_JUST_EXEC) | 0x10000 | 0x1007 | 0x0 | exits |
| service (both message types) | 0x0 | 0x7 | 0x10000 | exits |
| PAM wrapper (root run, both message types) | 0x0 | 0x7 | 0x1000046c0 (SIGTERM caught) | ignored |
| wait-for-session child | 0x0 | 0x1007 | 0x10000 | exits |

`SigIgn` 0x1000 is SIGPIPE, ignored by the agent. 0x7 comes from the background launch of the test runner, and is
the same for every tree. With the main-loop change alone, 10 lines differ: SIGTERM is blocked in the data-handling
process and in `logger` (`SigBlk 0x14000`), and logger no longer exits on SIGTERM. Fable reproduced the identity from
the exported patches and also checked the fork-server path: no change there.

### Committed tests (upstream layout, `qrexec/tests/socket/agent.py`, run through the upstream `./run-tests`)

| test | upstream main | main-loop change alone | this commit | release4.3 | release4.3 + commit |
|---|---|---|---|---|---|
| `test_no_wakeups_when_idle` | FAIL `5 != 0` | pass | pass | FAIL `5 != 0` | pass |
| `test_sigterm_while_trigger_socket_is_flooded` | pass | pass (has `sigpending`) | pass | pass | pass |
| `test_data_process_sigterm_not_blocked` | pass | FAIL `SigBlk 0x14000` | pass | pass | pass |
| `test_exec_service_sigterm_not_blocked` | pass | FAIL `SigBlk 0x14000` (logger) | pass | pass | pass |

On the v2 commit (no `sigpending` check) the flood test fails; see the table above. Logs: `logs/v3c-cs-*-committed.txt`.

Build/run: `USE_ASAN=1 xvfb-run -a ./run-tests` (clang, `-fsanitize=address,undefined`; the Makefiles add
`-Wall -Wextra -Werror`), socket vchan from qubes-core-vchan-socket `e1da6da` built in `deps/`, `PANDOC=true` (no
pandoc on the host), Python venv with pytest 9.2.0, pytest-asyncio, psutil, gbulb. In v3 everything ran in
`systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`. Wrappers: `scripts/qrx-run-tests.sh` (with rebuild)
and `scripts/qrx-pytest.sh` (no rebuild; optional coverage and CPU quota).

Full upstream suite (`./run-tests` = `pytest -v qrexec/tests`), compared test by test:

| tree | result | per-test outcomes vs. its base |
|---|---|---|
| main upstream `af10573` | 399 passed, 5 failed | - |
| this commit `8b65d12` | 403 passed, 5 failed | the 404 upstream tests: identical; 4 new tests pass |
| release4.3 `205db68` | 383 passed, 5 failed | - |
| release4.3 + `7e12797` | 387 passed, 5 failed | identical; 4 new tests pass |

The same 5 tests fail everywhere (`test_service_close_stdout_stderr_early`, `TestAgentStreams::test_buffer_stdin`,
`test_close_stdin_early`, `test_close_stdout_stderr_early`, `test_exit_before_closing_streams`): this host's `/bin/sh` is
dash, whose `read` needs a variable name, and those test services use bash-style `read` under `#!/bin/sh`. No sanitizer
report appears in any v3 log.

### Measurements (this commit, socket-vchan harness, `logs/v3-cs-branch-timing.txt`)

| check | upstream (v1 run) | this commit |
|---|---|---|
| idle agent context switches in 10 s | 9-10 | 0 |
| SIGTERM to an idle agent at 25 random times: max / mean latency | 3.6 / 2.3 ms | 3.2 / 1.6 ms |
| SIGTERM with a pending trigger client | 3.2 ms | 1.1 ms |
| SIGTERM while the trigger socket is flooded (16 flooders) | 3.2 ms (Fable; v2 commit: not within 10 s) | 1.1-4.4 ms (8 runs); 2.6-65 ms with `CPUQuota=100%` (3 runs) |
| incomplete trigger request closed after | 5.006 s | 5.004 s |
| two incomplete requests 2.5 s apart closed after | 5.504 / 5.006 s | 5.003 / 5.003 s |
| context switches in 3 s after both expired | 3 | 0 |
| `MSG_CONNECTION_TERMINATED` after the service ends | 0.7 ms | 0.7 ms |

RH, unpatched qrexec 4.3.15, read-only: 1.03 wakeups/s per qube (re-measured by me and by Fable). Expected saving:
about 1 wakeup per second per running qube; counts only, no CPU or power benefit measured.

### Security argument

Qube-side only: dom0's qrexec-daemon, policy and protocol are untouched, so dom0 handling of qube data is unchanged.
The trigger-request timeout is still enforced (now exactly 5 s after accept, before 5 to 6 s), and incomplete-request
eviction is unchanged. SIGTERM to the agent is honoured within milliseconds, idle or busy, as upstream. Every process the
agent starts has the same signal mask and dispositions as today. No new parsing, channel or privilege.

### Regression risks

- **Waiting without a timeout** relies on every event being signalled:
  - vchan data (checked before `ppoll`);
  - vchan buffer space (`libvchan_buffer_space()` requests a notification);
  - the trigger socket and the fork-server sockets;
  - SIGCHLD, which is unblocked only inside `ppoll`.

  This is sound by reading, and Fable re-checked it with races, bursts and a shim that reports the vchan as full. The
  real Xen "vchan full" path is still not exercised by any test.
- **SIGTERM.** Covered by the `sigpending()` check, the random-timing tests and the flood test. One case is the same
  as upstream on both trees: a SIGTERM during a blocking vchan send to a peer that never reads.
- **SIGCHLD.** A busy loop can postpone the reaping of children, as upstream already can (Fable), because SIGCHLD was
  already blocked outside `ppoll()`. That is not changed here.
- Child processes: no change (measured above).

### Upstream child behaviour (no follow-up commit prepared)

Upstream's children have two oddities.
- **SIGTERM is ignored without exec.** The data-handling process and the root PAM wrapper inherit the main loop's
  SIGTERM handler, which only sets a flag they never read.
- **logger inherits two dispositions.** It starts with SIGCHLD blocked and SIGPIPE ignored.

I found no harm from either:
- `qubes-qrexec-agent.service` uses `KillMode=process`.
- Nothing in Qubes sends SIGTERM to these processes.
- During shutdown, a data-handling process ends when its service or peer ends.

No effect was demonstrated, so no follow-up commit was prepared. Fable confirms these states are unchanged from
upstream.

**release4.3:** the commit (`7e12797`) changes the same lines as on main (checked with `diff -U0`) and is exported
separately; tests are in the tables above.

## 3. qubes-core-agent-linux: printer applet in Debian-based GUI qubes

Unchanged since v1 (patch re-exported and re-verified in v2 and v3). Fable's final review: CONFIRMED with a scope
correction, ship.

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
- It is installed for every distribution, like all other drop-ins, and has no effect where the base file is absent.

**Scope (Fable's correction).** Only templates that install the applet benefit. Debian installs
`print-applet.desktop` by default (qubes-core-agent Recommends system-config-printer). It is absent on real-hardware
Fedora 44 and on the lab's fedora-44-xfce and whonix-gateway-18 qubes; Fedora has it only with the optional
`system-config-printer-applet` package. So this is a saving for Debian-based qubes, not for every GUI qube.

**Wording (Fable).** `init/control-printer-icon.sh` is also called from the legacy sysvinit script
`vm-init.d/qubes-core:26`, so "it runs only as ExecStartPost of cups.service" holds for systemd qubes, which are all
current templates. The commit message is left as it is.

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

Edge cases (both verifiers, and Fable):
- A user who prints to a remote CUPS server through `client.conf`, without enabling the local service, loses the job
  tray icon.
- So does a user who starts `cupsd` by hand without the service flag.
- Both can enable the `cups` service, or copy `print-applet.desktop` to `~/.config/autostart/`, which takes priority
  over drop-ins.

Saving: about 18 MB of anonymous memory per Debian-based GUI qube with cups off (about 23 MB in qmemman's 1.3 x
accounting).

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

On `aws`, under `impl/vm-idle/`; every test command runs in `systemd-run --user --scope -p MemoryMax=4G
-p MemorySwapMax=0` (built into the wrappers):
- `scripts/run-mw-tests.sh` (fix 1, all compiler/sanitizer variants) -> `logs/mw-tests.txt`.
- `scripts/qrx-v3-final.sh`: flood-test repeats on six trees, child state (user and root), committed tests, full
  suites and timing -> `logs/v3-*`.
- `scripts/qrx-v3b.sh`: the re-run after the exit-status check was added to the flood test -> `logs/v3c-*`.
- `scripts/qrx-childstate.sh setup|run` (child state; the root part needs passwordless `sudo` and uses `deps/pam.d/`).
- `scripts/qrx-run-tests.sh TREE [pytest args]`: the upstream `./run-tests` with `USE_ASAN=1`.
- `scripts/qrx-pytest.sh TREE [pytest args]`: pytest without a rebuild; `QRX_COVERAGE=1` runs it under coverage like
  `./run-tests`, `QRX_SCOPE_PROPS="-p CPUQuota=100%"` limits the CPU.
- `scripts/test-print-applet-dropin.sh` (fix 3) -> `logs/print-applet-dropin.txt`.

## Not done / limits

- Gemini's review of the final commits was still running when this was written. Fable's review is done; see the
  verdicts in the Changelog.
- No patched qrexec-agent ran in a Xen qube. The "vchan full" path without a timeout is verified by reading and by
  Fable's shim only.
- The flood test cannot detect the v2 behaviour on a single CPU, and on 16 vCPUs it missed it in 1 of 52 runs.
  It never failed on the fixed commit, including at half a CPU.
- The PAM wrapper was observed with a test-only PAM configuration (rootok/permit), not a qube's real
  `/etc/pam.d/qrexec`.
- No real-hardware run of any patched binary; no power measurements.
- The `.gitlab-ci.yml` change in qubes-linux-utils (add `xen-devel`, run `make -C qmemman check`) was not run in GitLab.
- The qubes-core-agent-linux full `./run-tests` was not run (it needs qubes-utils libraries; the change is a data
  file); `qubesagent.test_xdg` was run.
