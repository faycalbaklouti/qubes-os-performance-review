# verify-impl-vm-idle-fable: hostile review of the final vm-idle commits

Verifier: anthropic/claude-fable-5-2, 2026-12-08. Report under review: `notes/impl-vm-idle.md` (v2).
My work dir: `verify-impl-vm-idle-fable/` (`scripts/`, `logs/`; built trees were deleted afterwards).
All trees I tested were built from the **exported patch files** applied to `git archive` of the upstream base,
not from the implementer's branches. Nothing was pushed, nobody was contacted, no lab qube was created or changed
(two read-only `qvm-run` checks in `sys-whonix` and `sys-net`).

## Verdicts

| # | Commit | Verdict | Ship? |
|---|---|---|---|
| 1 | qubes-linux-utils `b085942` (swapinfo) | CONFIRMED | **Ship** (main only) |
| 2 | qubes-core-qrexec `0614400` (main) / `12c32b7` (release4.3) | CONFIRMED-WITH-CORRECTIONS | **Ship only with the small SIGTERM follow-up below.** As exported it changes behaviour under load, which the coordinator's rule forbids |
| 3 | qubes-core-agent-linux `5319c39` (printer applet) | CONFIRMED-WITH-CORRECTIONS (scope) | **Ship** |

Evidence tiers I have: source reading; socket-vchan test harness on the AWS host (clang ASan/UBSan); read-only
observations of the real-hardware qube `disp4869` and of two lab qubes. **No patched binary ran on Xen or on real
hardware** (same limit as the implementer). I did not re-run the implementer's lab measurements (host disk at 98 %).

## Things that hold (checked independently)

- Upstream heads are unchanged (`git ls-remote` now): qrexec main `af10573`, release4.3 `205db68`; linux-utils main
  `caf6beb`, release4.3 `252cbdb`; core-agent main `573c5c0`, release4.3 `e1cf558`.
- Each exported patch applies with `git apply` and gives a tree identical (`diff -r`) to the implementer's branch:
  qrexec main, qrexec release4.3, linux-utils, core-agent (main; also applies on release4.3). sha256 prefixes match
  the report. The agent C diff is identical on main and release4.3 apart from context lines.
- Nothing else changed: qrexec = `agent/qrexec-agent.c` (+43/-3), `agent/qrexec-agent-data.c` (+6), tests (+100);
  linux-utils = 2 lines of C plus test, Makefile, CI, .gitignore; core-agent = one new 2-line file.

## 2. qrexec-agent (the commit to look at hardest)

### The one real problem: a busy main loop can now postpone SIGTERM

`ppoll()` only delivers a blocked-until-ppoll signal when **no file descriptor is ready**. Upstream had SIGTERM
unblocked, so the handler ran at once and the loop ended at its next iteration. With the commit, SIGTERM stays
pending as long as every `ppoll()` call finds something ready.

Demonstrated (harness, my test `test_c_sigterm_under_flood`: local processes connect to the trigger socket in a
tight loop, then SIGTERM is sent to the agent; `logs/adv-*.txt`, `logs/flood-fix.txt`):

| tree | flooders | time from SIGTERM to exit |
|---|---|---|
| upstream main | 6 | 3.2 ms |
| upstream release4.3 | 6 | 3.3 ms |
| main + patch | 6 | **not within 10 s**; 1.1 ms after the flood was stopped |
| release4.3 + patch | 6 | **2518 ms** |
| main + patch | 1 / 2 / 3 | 7.3 ms / 7.3 ms / 214 ms |

So the report's sentences "SIGTERM to the agent is still honoured within milliseconds" and "in practice the effect
is the same" are true only while the loop is not saturated. The implementer's timing table only measured an idle
agent and one pending client.

Impact, stated honestly: low. It needs a process inside the qube that saturates the agent's loop (the ASan build
needed 3 or more tight-loop flooders). Such a process can already delay shutdown by ignoring SIGTERM itself, and
systemd kills the agent after `TimeoutStopSec`. No security property is touched; dom0 is not involved. Upstream has
the same starvation for SIGCHLD (child reaping) today. But it is a behaviour change in a commit that is supposed to
have none.

Suggested follow-up, to squash into the commit (`scripts/suggested-sigterm-pending.diff`, 9 lines):

```c
static bool sigterm_pending(void)
{
    sigset_t pending;
    return sigpending(&pending) == 0 && sigismember(&pending, SIGTERM) == 1;
}
...
    while (!terminate_requested && !sigterm_pending()) {
```

Cost: one `rt_sigpending` call per loop iteration, none while idle. Tested by me in the harness only (tree `fix2`,
main): flood with 6 flooders -> exit after 3.2 ms; `test_no_wakeups_when_idle` still 0; the three committed tests
pass; full suite outcomes identical to the patched tree; child signal states identical to upstream. Not tested on
release4.3 or Xen, and not reviewed by anyone else.

### Lost-wakeup check: no race found

- Mask: `sigprocmask(SIG_BLOCK, {SIGCHLD, SIGTERM})`, then `selectmask` is emptied and passed to `ppoll()`
  (`agent/qrexec-agent.c` 1087-1094, 1125 in the patched tree). Both signals can therefore run their handler only
  inside `ppoll()`, which then returns `EINTR`, and the loop re-checks `terminate_requested` and `child_exited`.
  A signal that arrives anywhere else stays pending and interrupts the next `ppoll()` that would block.
- `ppoll_vchan()` uses a zero timeout when vchan data is ready; a pending signal then either interrupts it or stays
  pending. Nothing is lost in either case.
- `reap_children()` clears `child_exited` after its `waitpid` loop; safe because SIGCHLD is blocked there (unchanged).
- The agent is single-threaded in a real qube (`/proc/681/task` has 1 entry on `disp4869`). The socket vchan used
  by the tests has a helper thread, but it blocks all signals (`vchan/socket.c:75`), so the tests are a fair model.
- Race tests (`test_b_sigterm_races`): 20 + 3 x 120 fresh agents, SIGTERM sent 0-2 ms after the handshake, 0-0.6 ms
  after a trigger connect, 0-0.6 ms after a vchan message. Patched main and release4.3: 0 hangs, max 3.3 ms.
  Upstream showed the same numbers, so I did not reproduce upstream's "up to 1 s" window; that claim rests on
  reading the code (it is correct by reading).
- SIGCHLD (`test_d_service_burst`): 120 services in a row, `MSG_CONNECTION_TERMINATED` after the service ended:
  max 0.8 ms on all four trees, none lost. Without the 1 s tick a lost SIGCHLD would now hang forever; none seen.

### Child processes keep upstream's signal state

- Re-ran the implementer's child-state script from my own trees, as the test user and as root (PAM path, private
  mount namespace): 32 lines each. `diff` is empty for upstream main vs patched main, release4.3 vs patched
  release4.3, and main vs release4.3. The "wakeup change alone" tree differs in 10 lines (SIGTERM blocked in the
  data-handling process and in `logger`). This matches the report.
- Path the implementer did not measure: the **fork server**. `handle_new_process()` is shared with
  `qrexec-fork-server` (`agent/qrexec-fork-server.c:100`), so the new unblock also runs there. It is a no-op: fork
  server, its data-handling process, service and logger have identical `SigBlk/SigIgn/SigCgt` on all four trees
  (`test_f_fork_server_children`), and the agent forks nothing on that path.
- By reading: the wait-for-session child sets an empty mask before exec (line 570); `do_exec()` sets an empty mask
  for the service and the PAM wrapper (line 169); `handle_just_exec()` and `open_logger()` only run below the
  data-handling process. There is no other `fork`/`exec`/`system` in the main process.
- Still true and unchanged from upstream (not caused by this commit): the data-handling process and the root PAM
  wrapper ignore SIGTERM; `logger` starts with SIGCHLD blocked; the wait-for-session service starts with SIGPIPE
  ignored. PAM was a test-only config (`pam_rootok`/`pam_permit`), not a qube's real one.

### Trigger-request timeouts fire on time; no busy loop

`test_a_trigger_timeouts` (three incomplete clients, one sending 4 bytes after 1 s, one complete request in between):

| | upstream main | patched main |
|---|---|---|
| incomplete clients closed after | 5.004 / 5.505 / 5.006 s | 5.002 / 5.002 / 5.001 s |
| complete request forwarded to dom0 after | 0.4 ms | 0.4 ms |
| agent context switches during the ~8 s run | 11 | 9 (CPU 0.000 s) |
| `ppoll` timeout argument when idle (`/proc/PID/syscall`) | set | NULL |
| context switches in 3 s after the last expiry | 3 | 0 |

release4.3 gives the same picture. The timeout arithmetic in `trigger_clients_timeout()` matches the expiry
condition in `expire_trigger_clients()` (same clock, deadline = accept time + 5 s, zero when already past).

### vchan full / peer stalls

- Reading (Xen 4.19 `tools/libs/vchan/io.c:190-197`): `libxenvchan_buffer_space()` first requests a
  `VCHAN_NOTIFY_READ` notification and then reads the free space; `libxenvchan_data_ready()` does the same for
  writes. The report's claim is correct. The agent calls both before every blocking `ppoll()`, so a later read or
  write by dom0 raises an event. Upstream already depends on the same notification with no timeout at all:
  `libvchan_send()` in the trigger and `MSG_CONNECTION_TERMINATED` paths blocks in `libxenvchan_wait()`.
- History of the 1 s timeout: it comes from the original loop and no commit documents it as a workaround for
  missed events. Commit `216dba9` (2020) is the relevant lesson: "select will not notify us if there is data
  waiting already", i.e. state must be checked before blocking. The current loop does that for both directions
  (`libvchan_data_ready()` in `ppoll_vchan()`, `libvchan_buffer_space()` at the top of the loop), and both calls
  re-arm the notification. The old `libvchan_is_open` check after each wake-up was removed in `e40196d` (2020), so
  the tick does not detect a dead peer on upstream either.
- Harness with an `LD_PRELOAD` shim that reports the control vchan as full (`scripts/shim.c`,
  `test_e_vchan_full`; this forces the "poll only the vchan" branch, it does not model Xen notifications):
  pending clients still expire (5.004 / 5.001 s patched, 5.306 / 5.006 s upstream); a request sent while full is not
  forwarded on either tree; after space returns plus one vchan event it is forwarded in 0.4 ms (upstream 1.1 ms);
  SIGTERM while full exits in 3.2 ms; idle-and-full context switches in 3 s: 0 (upstream 3).
- A peer that never reads leaves the agent blocked inside `libvchan_send()`, exactly as upstream. SIGTERM is not
  acted on there on either tree.
- **Unverified: the real Xen path.** No test on Xen exercises "vchan full, no timeout".

### Tests re-run (pre/post)

| test | upstream main | wakeup change alone | patched main | release4.3 | patched release4.3 |
|---|---|---|---|---|---|
| `test_no_wakeups_when_idle` | FAIL `5 != 0` | pass | pass | FAIL `5 != 0` | pass |
| `test_data_process_sigterm_not_blocked` | pass | FAIL `SigBlk 0x14000` | pass | pass | pass |
| `test_exec_service_sigterm_not_blocked` | pass | FAIL `SigBlk 0x14000` | pass | pass | pass |

Full suite (`./run-tests`, clang ASan/UBSan): upstream main 5 failed / 399 passed plus the new idle test failing;
patched main 5 failed / 402 passed; release4.3 5 / 383 plus idle test failing; patched release4.3 5 / 386. The only
per-test difference is `test_no_wakeups_when_idle`. The 5 failures are the same dash `read` failures on every
tree. No sanitizer report in any log. Agrees with the report.

### Other corrections

- The saving is confirmed only as a count: 0 instead of 1 wake-up per second per qube. Real hardware, unpatched:
  743,374 switches in 718,900 s = 1.03/s (re-measured). No CPU or power benefit was measured anywhere.
- Open upstream PRs touch the same file ("agent: log calls passed to the fork server", "Avoid leaking file
  descriptors"); expect a rebase. I found no upstream PR for the idle wake-up.
- Only Fable reviewed these final commits here; a Gemini review of the final commits is not part of this file.

## 1. meminfo-writer swapinfo (`b085942`)

- Code: `prev_used_swap = -1` and `|| prev_used_swap < 0`. The sentinel cannot return because the variable is only
  assigned a value `>= 0`. First report is kept. Verified by reading and by the test's expected `0:swapinfo=0`.
- Tests re-run from the exported patch, plain flags (`-Wall -Wextra -Werror -O3`), gcc ASan/UBSan and clang
  ASan/UBSan: upstream source **4 of 5 scenarios fail** (50 swapinfo writes in 50 polls), patched **0 of 5 fail**
  (1 write). The only sanitizer output is the old misaligned load at `meminfo-writer.c:49`, identical before and
  after. Matches the report.
- Scope: only `main` / v4.4.0. release4.3 (v4.3.20) has no swapinfo code, and the real-hardware qube runs
  qubes-utils 4.3.19, so no released R4.3 system is affected today.
- dom0 use: `qubes/app.py:685` reads `memory/swapinfo` on demand for stats; qmemman watches only `memory/meminfo`.
  I found no other reader in the cloned repos. Security: unchanged, the qube could always write any value.
- Behaviour note (the report has it, keep it in the upstream message): swap that grows from 0 to 30 MB or less is
  no longer reported at all. Upstream reported the first non-zero sample and then also went stale, so accuracy is
  the same class (within the threshold), and the API documents the value as approximate.
- Not verified: the `.gitlab-ci.yml` change (never run); the lab numbers 269 -> 1 (not re-run; 269 in 30 s fits
  one write per 100 ms sample).

## 3. Printer applet drop-in (`5319c39`)

- Installed path: `make -C autostart-dropins install` puts it at
  `/etc/qubes/autostart/print-applet.desktop.d/30_qubes.conf` on main and on release4.3. Debian ships it through
  `etc/qubes/autostart/*` (`debian/qubes-core-agent.install:47`), the RPM through the `%config` glob
  (`core-agent.spec.in:977`). No packaging change needed.
- Behaviour, evaluated with the real `entry_should_be_started()` and Debian 13's `print-applet.desktop`:

  | tree | cups service off | cups service on |
  |---|---|---|
  | upstream main / release4.3 | started | started |
  | patched main / release4.3 | **not started** | started |

- Printing with cups enabled is unchanged: the flag file is the same one that lets `cups.service` start, and the
  applet only shows job status. `cups` is not in the default service list (`qubes-sysinit.sh:11`; not present in
  `/run/qubes-service` on `disp4869`).
- **Scope correction:** only templates that actually install the applet benefit. It is absent on real-hardware
  Fedora 44 (`system-config-printer-applet` not installed), on lab `sys-net` (fedora-44-xfce) and on lab
  `sys-whonix` (whonix-gateway-18). So this is a Debian-template saving, not "every GUI qube". The 18 MB figure and
  the three lab boots are the implementer's; I did not re-run them.
- Edge cases: remote CUPS through `client.conf` without the qube service (already in the report); a user who starts
  `cupsd` by hand without the service flag also loses the tray icon. Both can copy the entry to
  `~/.config/autostart/`.
- Small wording fix: `control-printer-icon.sh` is also called from the sysvinit script `vm-init.d/qubes-core:26`,
  so "runs only as ExecStartPost of cups.service" is true for systemd qubes only.

## Reproduce

On `aws`, in `verify-impl-vm-idle-fable/` (trees must be recreated from the patches first, see top):
`scripts/run.sh TREE [pytest args]`, `scripts/committed.sh`, `scripts/adv.sh` (`scripts/test_fable_adv.py`,
`scripts/shim.c`), `scripts/phase2.sh` (child state as user and root, full suites, flood sizes, suggested fix),
`scripts/applet.py TREE DESKTOP_FILE`. Logs: `logs/committed-*.txt`, `logs/adv-*.txt`, `logs/cs-*.txt`,
`logs/full-*.outcomes`, `logs/flood-fix.txt`, `logs/mw-tests.txt`.
