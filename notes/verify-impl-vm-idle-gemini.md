# Adversarial Verification of `notes/impl-vm-idle.md` (`gemini`)

Reviewer: `gemini` (`gemini-4-carbon`), 2026-12-08  
Target report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-vm-idle.md` (v3)  
Branches audited (`perf/vm-idle`, `r43-check/vm-idle`): `/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle/`  
Exported patches audited:
- `patches/qubes-linux-utils/vm-idle-0001-meminfo-writer-do-not-rewrite-swapinfo-on-every-samp.patch` (`b085942`, sha256 `ae5ea94f...`)
- `patches/qubes-core-qrexec/vm-idle-0001-agent-do-not-wake-up-every-second-when-idle.patch` (`8b65d12`, sha256 `c6ec1362...`)
- `patches/qubes-core-qrexec/vm-idle-release4.3-0001-agent-do-not-wake-up-every-second-when-idle.patch` (`7e12797`, sha256 `a05d69d4...`)
- `patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch` (`5319c39`, sha256 `1001fca6...`)

---

## Summary Verdict Table

| # | Repo / Commit / Patch | Target Branch(es) | Verdict | Ship / No-Ship | Summary of Independent Verification & Notes |
|---|---|---|---|---|---|
| 1 | `qubes-linux-utils` `b085942` (`vm-idle-0001-meminfo-writer-...patch`) | `main` (`caf6beb0f4a5`); `release4.3` unaffected | **CONFIRMED** | **SHIP (`main` only)** | Minimal 2-line `-1` sentinel fix (`qmemman/meminfo-writer.c:15,100`) + 5-scenario test harness. Re-tested pre/post with gcc, clang ASan + fatal UBSan, and `.gitlab-ci.yml` `--coverage`: fails 4/5 pre-fix (`50` `swapinfo` writes in 50 polls) -> passes 5/5 post-fix (`1` write). Minor CI nit: `.gitlab-ci.yml` `after_script` omits `(cd qmemman; gcov *.c \|\| :)`. |
| 2 | `qubes-core-qrexec` `8b65d12` (`main`) / `7e12797` (`release4.3`) (v3) | `main` (`af105736920a`) & `release4.3` (`205db68abd6d`) | **CONFIRMED** | **SHIP (`main` & `release4.3`)** | Race-free idle waiting (`timeout == NULL` when no trigger client pending), `SIGTERM` blocked outside `ppoll()`, v3 `sigterm_pending()` (`sigpending()`) loop guard fixing `SIGTERM` starvation under fd saturation, `volatile sig_atomic_t`, and `SIG_UNBLOCK` of `SIGTERM` in `handle_new_process()` child. All 4 committed tests re-run under clang ASan + fatal UBSan (pre-fix fails idle test; v2 `0614400` fails flood test; v3 `8b65d12`/`7e12797` passes all 4). Live signal-state & `SIGTERM` check across **39 observations** (user, root PAM wrapper, `open_logger`, `do_exec` RPC & legacy shell, `wait-for-session`, `qrexec-fork-server`) matches upstream **39/39** (`diff` empty). |
| 3 | `qubes-core-agent-linux` `5319c39` (`vm-idle-0001-Start-the-printer-applet-...patch`) | `main` (`573c5c057134`) & `release4.3` (`e1cf5585c031`) | **CONFIRMED** | **SHIP (`main` & `release4.3`)** | 2-line `autostart-dropins/print-applet.desktop` (`AutostartCondition=if-exists /run/qubes-service/cups`). Verified `app-menu/qubes-session-autostart:37-68` supports absolute `if-exists` paths on both `main` and `release4.3`. Re-tested pre/post against Debian 13 `print-applet.desktop`: `cups_off` `True -> False`, `cups_on` `True -> True`, `~/.config/autostart` user override `True -> True`, `qubesagent.test_xdg` `OK`. |
| 4 | Adaptive `meminfo-writer` back-off (deferred / not implemented) | n/a | **CONFIRMED** | **DO NOT SHIP (correctly omitted)** | Properly omitted in accordance with both earlier adversarial reviews; Section 4 accurately captures the burst-margin, `MemAvailable`, cap, and `qmemman`-churn prerequisites. |

### Patch Export, `git am`, Hygiene & Upstream Check
- Every exported patch file matches `git format-patch` of its corresponding branch commit byte-for-byte (`diff -u` empty) and applies cleanly with `git am` onto fresh detached worktrees of `origin/main` and `origin/release4.3`, producing trees identical to `perf/vm-idle` and `r43-check/vm-idle`.
- Author, `Co-authored-by: sisyphus-dev-ai <sisyphus-dev-ai@users.noreply.github.com>` trailer, absence of `Signed-off-by`, and secret regex scan (`CLEAN`) verified across all four patch files.
- Checked open PRs on GitHub (`api.github.com/repos/QubesOS/{qubes-linux-utils,qubes-core-qrexec,qubes-core-agent-linux}/pulls?state=open`) on 2026-12-08: none duplicate or conflict with these commits (`qubes-core-qrexec#252` touches `handle_server_exec_request_do`, non-overlapping).

---

## 1. Detailed Review: `qubes-core-qrexec` (`8b65d12` on `main` / `7e12797` on `release4.3`)

### a. Code & Main-Loop Lost-Wakeup / Race Audit (`agent/qrexec-agent.c`, `libqrexec/txrx-vchan.c`)
1. **`ppoll()` signal mask & lost-wakeup safety (`agent/qrexec-agent.c:1077-1138`):**
   - Outside `ppoll()`, `SIGCHLD` and `SIGTERM` are blocked via `sigprocmask(SIG_BLOCK, ...)` (`:1096-1102`), and `selectmask` is emptied (`:1103`) before being passed to `ppoll_vchan(ctrl_vchan, fds, nfds, timeout, &selectmask)` (`:1134`).
   - Any `SIGTERM` or `SIGCHLD` arriving after the `while` condition (`:1109`) or `if (child_exited)` (`:1114`) stays pending while blocked and is atomically unmasked by `ppoll(2)`. On Linux (`fs/select.c`), `ppoll(2)` returns `-ERESTARTNOHAND` -> `EINTR` whenever a signal handler is invoked, **ignoring `SA_RESTART`** (`signal(7)`), so `ppoll(..., NULL, &selectmask)` never restarts after `sigchld_handler` or `sigterm_handler`.
   - `terminate_requested` (`:88`) is now `static volatile sig_atomic_t`, eliminating C11 `7.14.1.1p5` undefined behaviour on asynchronous signal writes.
2. **v3 `sigterm_pending()` saturation fix (`agent/qrexec-agent.c:778-782, 1109`):**
   - In Linux `sys_ppoll`, `signal_pending(current)` aborts `do_poll()` only when `count == 0 && !timed_out`; if any polled fd is already ready (`count > 0`, e.g. a flooded `trigger_fd` or `zero_timeout` when `libvchan_data_ready(ctrl) > 0`), `sys_ppoll` returns `count >= 0` and `restore_saved_sigmask_unless(ret == -ERESTARTNOHAND)` re-blocks `SIGTERM` before returning to userspace without invoking `sigterm_handler`.
   - In v2 (`0614400`), continuous readiness on `trigger_fd` could starve `SIGTERM` delivery indefinitely (reproduced live below).
   - v3 adds `sigterm_pending()` (`sigpending(&pending) == 0 && sigismember(&pending, SIGTERM) == 1`) to `while (!terminate_requested && !sigterm_pending())`.
   - **Safety & zero-regression check on `sigterm_pending()`:**
     - **Idle cost:** `0` syscalls while sleeping in `ppoll()`; 1 fast `rt_sigpending` syscall per active wakeup iteration.
     - **Clean exit with pending `SIGTERM`:** When `sigterm_pending()` exits the `while` loop, `SIGTERM` remains blocked throughout `libvchan_close(ctrl_vchan)`, `unlink(agent_trigger_path)`, and `exit(0)`, so the agent always performs cleanup and exits with status `0` (not `WTERMSIG == 15`). Even if unblocked later, `sigterm_handler` is still installed.
     - **No leak of pending `SIGTERM` across `fork()`:** If `SIGTERM` becomes pending during `handle_server_cmd()` right before `handle_new_process()` calls `fork()`, Linux/POSIX `fork(2)` clears the pending signal set in the child (`child->pending` starts empty), so unblocking `SIGTERM` in the child at `qrexec-agent-data.c:347` cannot spuriously deliver the parent's pending `SIGTERM` to the child.
3. **Trigger client timeouts (`agent/qrexec-agent.c:875-906, 1117-1118`):**
   - When no `trigger_clients[i].fd != -1` exists (`!oldest`), `trigger_clients_timeout()` returns `NULL` without calling `clock_gettime()`.
   - When one or more incomplete trigger clients exist, it computes the exact `CLOCK_MONOTONIC` time remaining until `oldest->accepted_at + TRIGGER_CLIENT_TIMEOUT` (`5 s`), normalizes negative `tv_nsec`, clamps already-elapsed deadlines to `{0, 0}` (preventing negative `timespec` `EINVAL` in `ppoll()`), and falls back to `{1, 0}` if `clock_gettime()` fails.
   - If `expire_trigger_clients()` runs a few nanoseconds before the deadline and `trigger_clients_timeout()` runs a few nanoseconds after, `{0, 0}` causes one immediate non-blocking `ppoll()` return followed by expiry on the next iteration.
4. **`ctrl_vchan` full / peer-stall behaviour (`agent/qrexec-agent.c:1120`, `xen-vchan-io.c:96-113,148-155,190-197,302-305`):**
   - When `libvchan_buffer_space(ctrl_vchan) <= sizeof(struct msg_header)`, `nfds` remains `1` (polling only `ctrl_vchan`) and `timeout` is `NULL` (or the oldest pending trigger deadline, which still expires on time even while `ctrl_vchan` is full).
   - Verified in Xen's `libxenvchan` (`xen-vchan-io.c:190-197`) that `libxenvchan_buffer_space()` calls `request_notify(ctrl, VCHAN_NOTIFY_READ)` (`__sync_or_and_fetch` + `xen_mb()`) *before* reading `wr_cons`, while peer `do_recv()` (`:302-305`) updates `rd_cons` + `xen_mb()` *before* `send_notify(ctrl, VCHAN_NOTIFY_READ)` -> `xenevtchn_notify()`. Thus a peer draining `ctrl_vchan` cannot race with `ppoll(fds, 1, NULL, &selectmask)`.
   - Verified `qrexec-agent`'s main loop never called `libvchan_is_open(ctrl_vchan)` upstream either, so removing the 1 s timeout does not alter peer-disconnect detection.
   - *Evidence boundary:* Verified by reading `vchan-xen` / `libxenvchan` and testing `vchan-socket`; as `impl-vm-idle.md` states honestly, no patched `qrexec-agent` binary was run inside a live Xen qube.
5. **Nothing else changed:** `git diff af105736920a..8b65d12` touches only `agent/qrexec-agent-data.c` (+6), `agent/qrexec-agent.c` (+55/-2), and `qrexec/tests/socket/agent.py` (+166/-2). `7e12797` on `release4.3` has the exact same C and test hunks adjusted only for `release4.3`'s 4-argument `handle_new_process_common()` context.

### b. Every Fork/Exec Signal State & Re-Check of Earlier v1/v0 Leak
Re-built `origin/main` (`af10573`), v2 (`0614400`), v3 (`8b65d12`), `origin/release4.3` (`205db68`), and `release4.3` v3 (`7e12797`) with `clang -Wall -Wextra -Werror -fsanitize=address,undefined` (`UBSAN_OPTIONS=halt_on_error=1`) inside `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`:

1. **Re-run of the 4 committed tests (`qrexec/tests/socket/agent.py`):**
   ```text
   --- main-orig (af10573) ---
   test_no_wakeups_when_idle                    FAILED (AssertionError: 5 != 0)
   test_sigterm_while_trigger_socket_is_flooded PASSED
   test_data_process_sigterm_not_blocked        PASSED
   test_exec_service_sigterm_not_blocked        PASSED

   --- main-v2 (0614400, before sigpending fix) ---
   test_no_wakeups_when_idle                    PASSED
   test_sigterm_while_trigger_socket_is_flooded FAILED
   test_data_process_sigterm_not_blocked        PASSED
   test_exec_service_sigterm_not_blocked        PASSED

   --- main-v3 (8b65d12) & r43-v3 (7e12797) ---
   test_no_wakeups_when_idle                    PASSED
   test_sigterm_while_trigger_socket_is_flooded PASSED
   test_data_process_sigterm_not_blocked        PASSED
   test_exec_service_sigterm_not_blocked        PASSED
   ```
   (Earlier intermediate run without `handle_new_process()` `SIG_UNBLOCK` also confirmed both `test_data_process_sigterm_not_blocked` and `test_exec_service_sigterm_not_blocked` fail with `SigBlk 0x14000`.)

2. **Live signal-state (`SigBlk`, `SigIgn`, `SigCgt`) & `SIGTERM` reaction across all fork/exec paths (`origin/main` vs `8b65d12`):**
   - **Direct `qrexec-agent` paths (`test_vmidle_childstate.py`, run both as unprivileged user and as `root` in an isolated `unshare -m` mount namespace exercising `do_exec()` PAM):**
     - `connecting/data` (`handle_new_process` child waiting for data vchan): `SigBlk=0x10000` (`SIGCHLD` only; `SIGTERM` unblocked), `SigIgn=0x1000` (`SIGPIPE`), `SIGTERM` caught & ignored (`exited=False`).
     - `exec_cmdline/data(in ppoll)`: `SigBlk=0x0`, `SigIgn=0x1000`, `SIGTERM` caught & ignored (`exited=False`).
     - `exec_cmdline/logger` & `just_exec/logger` (`open_logger()` -> `/usr/bin/logger`, the exact path of our earlier live leak reproduction): `SigBlk=0x10000` (`SIGTERM` **not** blocked), `SigIgn=0x1000`, `SigCgt=0x0`, **`SIGTERM` terminates `logger` (`exited=True`)**.
     - `exec_cmdline/service` & `just_exec/service` (`do_exec()` -> `exec_qubes_rpc2()`): `SigBlk=0x0`, **`SIGTERM` terminates service (`exited=True`)**.
     - `exec_cmdline/pam-wrapper` & `just_exec/pam-wrapper` (`do_exec()` root parent waiting on `waitpid` before `pam_close_session()`): `SigBlk=0x0`, `SIGTERM` caught & ignored (`exited=False`), preserving upstream PAM session cleanup (fixing the v1 exit-143 regression).
     - `wait_for_session/child` (`wait_for_session_maybe()` -> `exec_wait_for_session()`): `SigBlk=0x0`, `SigIgn=0x1000`, **`SIGTERM` terminates child (`exited=True`)**.
   - **Additional `qrexec-fork-server` & legacy non-`QUBESRPC` shell paths (`TestGeminiFS`):**
     ```text
     GSTATE fork_server/daemon: name=qrexec-fork-server SigBlk=0x0 SigIgn=0x11000 SigCgt=0x4c0
     GSTATE fs_exec/data: name=qrexec-fork-server SigBlk=0x0 SigIgn=0x1000 SigCgt=0x1000106c0
     GSTATE fs_exec/logger: name=logger SigBlk=0x0 SigIgn=0x1000 SigCgt=0x0
     GSTATE fs_exec/service: name=qubes.Service SigBlk=0x0 SigIgn=0x0 SigCgt=0x10002
     GSTATE legacy_shell/service: name=sh SigBlk=0x0 SigIgn=0x0 SigCgt=0x10002
     GTERM fs_exec/data: survived=False
     GTERM fs_exec/logger: survived=False
     ```
   - `diff -u` across all **39** recorded state and `SIGTERM` lines between `origin/main` (`af10573`) and `8b65d12` is **empty (39/39 identical)**.
   - *(Note on `qrexec-fork-server` sharing `handle_new_process()` in `qrexec-agent-data.c`: on real hardware `disp4869`, `/proc/978/status` confirms `qrexec-fork-server` runs with `SigBlk: 0000000000000000`, so `sigprocmask(SIG_UNBLOCK, {SIGTERM}, NULL)` in `qrexec-fork-server` children is a pure no-op.)*

### c. Evidence, Impact & Security
- **Real-hardware arithmetic check (`disp4869`, read-only):** `/proc/681/schedstat` at age `718,672.3 s` has `743,131` slices = **`1.0340 wakeups/s`** (`27.89 s` total CPU), matching `impl-vm-idle.md` (`1.034 wakeups/s`). Saving ~1 wakeup/s per running qube is accurate and conservatively stated without claiming unmeasured CPU/power percentages.
- **Security:** Strictly qube-side; dom0 `qrexec-daemon`, RPC policy evaluation, and vchan wire protocol are untouched (Hard Security Invariants #1–#4 preserved). The 5 s `TRIGGER_CLIENT_TIMEOUT` and oldest-client eviction at `MAX_FDS` remain enforced (more accurately: 5.0 s instead of 5.0–6.0 s), and `SIGTERM` remains responsive under trigger-socket flooding.

---

## 2. Sanity-Check: `qubes-linux-utils` `b085942` (`memory/swapinfo` every sample)

- **Code & scope:** `qmemman/meminfo-writer.c:15` (`long prev_used_swap = -1;`) and `:100` (`|| prev_used_swap < 0`). `prev_used_swap` is updated only inside `if (used_swap >= 0)` (`:96-105`), so `-1` cannot recur and `used_swap - (-1)` in `long long` (`:97`) cannot overflow. Scope is accurately stated as `main` / `v4.4.0` only (`origin/release4.3` `252cbdb3450b` = `v4.3.20` has no `swapinfo` code), and PCI qubes with `maxmem=0` (`sys-net`, `sys-usb`) are properly excluded from the desktop write-rate impact.
- **Independent pre/post test re-run:**
  - Production `meminfo-writer` builds cleanly with both `gcc` and `clang` (`-Wall -Wextra -Werror -g -O3`).
  - `make -C qmemman check` re-run pre-fix (`origin/main:qmemman/meminfo-writer.c` + new test) vs post-fix (`b085942`) under:
    1. default `-Wall -Wextra -Werror -g -O3`,
    2. `clang -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover=all`, and
    3. `.gitlab-ci.yml` exact coverage flags (`CFLAGS="--coverage -DCOVERAGE" LDFLAGS="--coverage"` + `gcov`):
    - **Pre-fix:** `4 of 5 scenarios failed` (`1 meminfo + 50 swapinfo writes` in 50 idle zero-swap polls).
    - **Post-fix:** `0 of 5 scenarios failed` (`1 meminfo + 1 swapinfo writes`; `0 -> 51200 -> 0` produces `3` writes; sub-threshold `0 -> 20480 -> 40960` produces `2` writes).
- **Security & behaviour:** Qube-side (and dom0's own writer reporting dom0); dom0 `qubes/app.py` reads `memory/swapinfo` only on demand without watches and `qmemman` ignores it. The sub-30 MB threshold behaviour starting from `0` now matches `memory/meminfo` and is explicitly documented in both the commit message and `impl-vm-idle.md`.
- **Minor non-blocking nit:** `.gitlab-ci.yml` adds `make -C qmemman check` under `--coverage`, which passes and generates `.gcda`/`.gcno` files (`72.08%` of `meminfo-writer.c`), but `.gitlab-ci.yml`'s `after_script` only runs `gcov *.c` in `qrexec-lib` and `gptfixer` (not `qmemman`), and `qmemman/Makefile` `clean:` does not remove `*.gcda *.gcno`. Does not affect correctness or CI pass/fail. **Verdict: CONFIRMED — SHIP (`main` only).**

---

## 3. Sanity-Check: `qubes-core-agent-linux` `5319c39` (`print-applet.desktop` drop-in)

- **Code & packaging:** Adds 2-line `autostart-dropins/print-applet.desktop` (`[Desktop Entry]` / `AutostartCondition=if-exists /run/qubes-service/cups`), matching `autostart-dropins/org.gnome.Evolution-alarm-notify.desktop`.
  - Verified `git diff origin/release4.3 origin/main -- app-menu/qubes-session-autostart` is empty: `release4.3` (`e1cf5585c031`, `v4.3.48`) already has `check_file_existence()` supporting absolute paths (`os.path.isabs(path)`) in `AutostartCondition` (`:37-42,56-62`).
  - `autostart-dropins/Makefile` installs `/etc/qubes/autostart/print-applet.desktop.d/30_qubes.conf`, covered by `etc/qubes/autostart/*` in `debian/qubes-core-agent.install` and `%config /etc/qubes/autostart/*/*.conf` in `rpm_spec/core-agent.spec.in`.
- **Independent pre/post test re-run:**
  - Tested `origin/main`, `perf/vm-idle` (`5319c39`), `origin/release4.3`, and `r43-check/vm-idle` (`6af3086`) against Debian 13's `system-config-printer_1.5.18-4_all.deb` `/etc/xdg/autostart/print-applet.desktop` through `qubes-session-autostart`'s `process_autostart(["X-QUBES", "X-AppVM"])`, plus `python3 -m unittest qubesagent.test_xdg`:
    ```text
    origin/main         : dropin=False cups_off=True  cups_on=True  home_override_cups_off=True  (test_xdg: OK)
    perf/vm-idle        : dropin=True  cups_off=False cups_on=True  home_override_cups_off=True  (test_xdg: OK)
    origin/release4.3   : dropin=False cups_off=True  cups_on=True  home_override_cups_off=True  (test_xdg: OK)
    r43-check/vm-idle   : dropin=True  cups_off=False cups_on=True  home_override_cups_off=True  (test_xdg: OK)
    ```
- **Security & regressions:** Pure GUI tray-icon autostart condition inside the qube; zero dom0 impact. `init/control-printer-icon.sh` is wisely left untouched. Note for completeness: `/etc/qubes/autostart/*.d/` drop-ins are evaluated by `qubes-session-autostart` (standard Qubes seamless GUI sessions), not if a user launches a standalone full desktop session (`xfce4-session`/`gnome-session`) bypassing `qubes-session` (same as all other `autostart-dropins/`). Remote-CUPS (`client.conf`) users with local `cups` service disabled can enable `cups` or copy `print-applet.desktop` to `~/.config/autostart/` (verified above). **Verdict: CONFIRMED — SHIP (`main` & `release4.3`).**

---

## 4. Not Done / Scope Boundaries
- No live Xen-qube execution of the patched `qrexec-agent` binary (`ctrl_vchan` full path verified via `libxenvchan` source audit; socket-vchan flood, idle, leak, and child-state suites re-run live on AWS).
- Full 404-test `qubes-core-qrexec` suite was not re-run end-to-end by me after the v3 update (spot-verified `impl-vm-idle`'s v3 logs and re-ran all 4 new tests + 39-point child-state/fork-server/PAM matrix directly on `8b65d12` / `7e12797`).
