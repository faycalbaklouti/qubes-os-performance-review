# Live lab run for QubesOS/qubes-core-qrexec#259 (qrexec-agent: no wakeup every second when idle)

This is the raw record of the run that the PR body cites as "In a Fedora 44 qube on nested Qubes 4.3 (real Xen)". It
ran on 2026-12-09 in the nested Qubes OS 4.3.2 lab (KVM on an AWS host, Xen 4.19.6 inside), in a Fedora 44 qube with
the stock qrexec 4.3.15 packages.

- Code tested: `tested-release4.3.patch`, the PR commit on top of v4.3.15. Its non-test `+`/`-` lines are identical to
  those of the PR head `5bd4768654d8` (checked 2026-12-12).
- Idle agent, main-thread context switches per 60 s: stock 60, 64, 63, 60; with the change 0, 0, 0. The idle agent
  waits in `ppoll` with a timeout pointer (stock) or with `0x0`, no timeout (with the change).
- These are wakeup counts, not durations. The PR's separate end-to-end run on bare-metal Qubes OS 4.3.2 (KSM off) is
  published in the security-lab repository and linked from the PR.

Below is the lab node's full record, unchanged except that a `lab/X` path in it is `X` in this folder.

---

# Live check on Xen: PR "agentidle" (qubes-core-qrexec, "agent: do not wake up every second when idle")

- What was tested: the release4.3 variant of the PR, `agentidle/out-release4.3/0001-agent-do-not-wake-up-every-second-when-idle.patch` (sha256 `18d04183b7fd903f1fb0915c82e66d296f0607d67c4c3cb7acbb9ab0c2be30ab`). It is the PR commit on top of release4.3 `205db68a` (tag v4.3.15).
- When and where: 2026-12-09, 16:04-17:03 UTC, in the shared nested Qubes OS 4.3.2 lab (KVM on the AWS host, qemu pid 4125789, Xen 4.19.6 inside).
- How the lab was driven: only through `/srv/qubes-lab/scripts/dom0-exec-locked.sh` (hvc1 console, flock), called by my logging wrapper `lab/d0.sh`.
- Raw outputs: AWS `/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/qrexec/lab/raw/`.
  - One file per dom0 call, named `HHMMSS-<name>.txt` (host UTC start time). Each holds the exact command, the output, the rc, and the host `pgrep` before and after.
  - `*-host-sampler.txt`: host-side activity recorded every 2 s during measurements.
- Evidence tier: a live run on Xen in a nested lab. Only counts and pass/fail results are claimed. The few durations below compare the two agents inside this lab; they are not speed claims.

## Verdict: PASS

| PASS condition | Result | Raw files |
|---|---|---|
| Stock agent: `wakeups_60s` >= 50 in each 60 s idle window | 60, 64, 63, 60 (4 windows) | `162420-window-S1-stock.txt`, `162708-window-S2-stock-after-calls.txt`, `163112-window-S2b-stock-after-calls2.txt`, `164702-window-S3-stock-after-ab1.txt` |
| Patched agent: `wakeups_60s` <= 2 in each 60 s idle window | 0, 0, 0 (3 windows: after the install, after the request's bursts, after the ABAB bursts) | `163341-window-P1-patched.txt`, `163847-window-P2-patched-after-calls.txt`, `170057-window-P3-patched-after-abab.txt` |
| Every qrexec call that works with the stock agent also works with the patched one | The request's single calls and its 200-call run at `-P 8` give identical results. Allowed qube->dom0 calls hang at the same rate with both agents: 2 of 400 calls each, all in dom0's data-vchan setup, none in the agent's part (section 6). | sections 4 and 6 |
| SIGTERM / stop of qubes-qrexec-agent works with the patched agent | Three `systemctl restart` stops ended with "Deactivated successfully" 3.9, 6.6 and 3.2 ms after "Stopping". `qvm-shutdown --wait --timeout 60` returned rc 0 after 9.5 s, and the agent stopped cleanly during it. | `164544-sigterm-patched.txt`, `164601-switch-to-stock-1.txt`, `165543-switch-to-stock-R3.txt`, `170204-shutdown-step8.txt` |
| Nothing hangs | No hang is caused by the patched agent. The only hangs seen are allowed qube->dom0 calls, at the same rate with the stock agent (section 6). | section 6 |

**The request's own PASS list** (HANDOFF "Live check request", with the review's finding 2 applied) is met:
- step 3 printed `BUILD_OK` (offline variant, see section 7);
- step 4: stock 60 (>= 50); patched 0 after the install and 0 after the bursts (<= 2);
- step 5 printed `ok`;
- step 7: 100 of 100 dom0->qube calls exited 0 at `-P 20` and at `-P 8` with both agents. The 200 qube->dom0 calls give the same `sort | uniq -c` output with both agents (`200 126`), and none ends with 124;
- step 8 exited 0 after 9.5 s.

**How wakeups were counted:**
- The method is the request's step-4 command, run in the qube with `qvm-run -u root --pass-io`. It sums the voluntary and nonvoluntary context switches of the qubes-qrexec-agent MainPID from `/proc/PID/status`, reads them after `sleep 2` and again after `sleep 60`, and prints the difference.
- The same windows also read the idle agent's current system call from `/proc/<pid>/syscall`. In every window it is `ppoll` (271). The third value is the timeout pointer:
  - stock: a real pointer (`0x7ffc8f1b8830` before the install, `0x7ffea62a4300` in S3);
  - patched: `0x0` (no timeout) in P1, P2 and P3.

  This shows directly that the patched agent waits without a timeout.

## 1. Lab, preconditions and versions

**Preconditions** (`160401-probe.txt`):
- dom0 answered the first locked call within 3.9 s (`DOM0_LIVE_OK`; Xen 4.19.6; total memory 16383 MiB, free 6621 MiB).
- qubesd, qubes-qmemman, qubes-qrexec-policy-daemon, xenstored and xenconsoled are active. qmemman's MainPID is 42149, the stock qmemmand left by the qmemman lane.
- Running: dom0, sys-firewall, sys-net, sys-usb, sys-whonix. There are no perf2b2-* qubes (`perf2b2_qubes=0`).
- On the host, the only matching process is the lab's qemu; no dom0-exec was in flight.

**dom0 packages** (`160443-versions-dom0.txt`):
- Qubes release 4.3.2 (R4.3); qubes-core-dom0 4.3.53-1.fc41.
- qubes-core-qrexec, qubes-core-qrexec-dom0 and qubes-core-qrexec-libs 4.3.15-1.fc41. `rpm -V` shows no difference for any of them.
- qubes-core-dom0-linux 4.3.26; qubes-core-admin-client 4.3.36; qubes-utils 4.3.19.
- xen, xen-hypervisor and xen-runtime 4.19.6-7.fc41. The running hypervisor was built "Fri Dec 4 04:44:15 UTC 2026".
- dom0 kernel 6.18.64-1.qubes.fc41.

**Template fedora-44-xfce** (read inside the throwaway AppVM, `160815-versions-qube.txt`):
- qubes-core-qrexec-vm, qubes-core-qrexec-libs and qubes-core-qrexec 4.3.15-1.fc44. This matches release4.3 `205db68a` (v4.3.15), so no other tag was needed.
- qubes-core-agent 4.3.48-1.fc44; qubes-libvchan-xen 4.2.8-1.fc44; qubes-gui-agent 4.3.21-1.fc44; Fedora 44; VM kernel 6.18.64-1.qubes.fc41.
- `getenforce`: **Enforcing** (targeted policy). The template has the feature `selinux 1`.
- The stock `/usr/lib/qubes/qrexec-agent`:
  - sha256 `f99fd87a97fe0806a7a700775ebc688916da154c22144fcdfbcfee13f5fb4236`;
  - label `system_u:object_r:qubes_qrexec_agent_exec_t:s0`;
  - runs as `system_u:system_r:local_login_t:s0-s0:c0.c1023` (set by the unit's `SELinuxContext=`);
  - `rpm -V qubes-core-qrexec-vm` is OK.

**Freshness** (read-only, from the Qubes repository metadata, fetched on the AWS host at 2026-12-09T16:20:43Z; `lab/freshness/newest.txt`):
- The newest qubes-core-qrexec, -vm, -libs and -dom0 in r4.3 `current` and `current-testing` is 4.3.15, for both vm/fc44 and dom0/fc41.
- `security-testing` (vm/fc44 and dom0/fc41) has no qrexec package. The newest qubes-libvchan-xen is 4.2.8.
- So the qrexec packages tested are the latest ones.
- dom0's other packages were not re-checked in this session. LAB-STATE.md (13:20 UTC) reports no dom0 update available, also with security-testing.

## 2. Throwaway qube, patch and build

1. **Qube** (`160603-create-start.txt`): `qvm-create --class AppVM --template fedora-44-xfce --label red perf2b2-agentidle`.
   - netvm sys-firewall, memory 400 MB (maxmem 4000), 2 vCPUs, pvh, guivm dom0.
   - `qrexec_timeout 600` was set on this qube only, because starts are slow on a loaded host.
   - `qvm-start` returned rc 0 after 37.3 s.
2. **Patch** (`160833-xfer-verify.txt`): copied into the qube as `/home/user/agentidle.patch`. It went as gzip+base64 in 3 chunks over hvc1, straight into `qvm-run` stdin; nothing was written in dom0. sha256 in the qube: `18d04183...0ab`.
3. **The request's in-qube network build failed.** The qube has no working internet through sys-firewall and sys-net:
   - dnf: `Curl error (28): Timeout was reached ... Connection timed out after 30001 milliseconds` (`161747-build-tools-check.txt`);
   - `curl https://github.com/...`: `http=000` at MTU 1500 and at MTU 1400 (`161533-net-mtu-test.txt`), then a plain connection timeout (`161659-net-csum-test.txt`).

   sys-* qubes are off-limits, so the build was done offline from the same source, with the same build commands:
   - **On the AWS host** (`lab/build-src/ls-remote.txt`, `lab/build-src/git-log.txt`):
     - fresh `git clone https://github.com/QubesOS/qubes-core-qrexec` and `git checkout 205db68a` (tag v4.3.15; `git ls-remote` showed release4.3 = `205db68a` at 16:18:28Z);
     - `git -c user.name=t -c user.email=t@t am` of the same patch file;
     - result: tree `3eba2e2e87c6563e2c3138f75e0f055fd5c32aa4`, the lane's recorded release4.3 tree (`TREE_MATCH_R43`).
   - **Copied into the qube** (79 base64 chunks, raw files `*-xfer2-*.txt`):
     - that tree's `agent/`, `libqrexec/` and `version`, with a sha256 manifest of every file;
     - the two missing build dependencies as signed RPMs: pam-devel-1.7.2-2.fc44 (Fedora updates) and qubes-libvchan-xen-devel-4.2.8-1.fc44 (Qubes r4.3 current). These are the versions dnf had picked in the failed attempt.
     - gcc 16.2.1, make and pkgconf were already in the template.
   - **In the qube** (`162347-build2-offline.txt`; the first lines of its log are in `162415-pre-S1-state.txt`):
     - all three bundle parts pass `sha256sum -c`;
     - `rpm -K` prints `digests signatures OK` for both RPMs, checked against the Fedora 44 and Qubes 4.3 keys in the template's rpmdb; then `rpm -ivh` of both;
     - the source manifest checks OK (`SRC_MANIFEST_OK`). `agent/qrexec-agent.c` has sha256 `bd642e4a...`, the same as `git show HEAD:agent/qrexec-agent.c` on the host;
     - then the request's commands: `make -C libqrexec all`, `make -C agent qrexec-agent` (0 `warning:` lines with the Makefiles' `-Wall -Wextra -Werror`), `install -m 755 agent/qrexec-agent /root/qrexec-agent.patched`;
     - **finding 2a:** `chcon --reference=/usr/lib/qubes/qrexec-agent /root/qrexec-agent.patched`.
   - **Result:**
     - `ls -Z` shows `system_u:object_r:qubes_qrexec_agent_exec_t:s0` for both files, and `getenforce` is `Enforcing`;
     - the patched binary's sha256 is `251ba3fa7c4e3f190d5628c7d9aac5eef9c6f49fcef20d36c8ad2783766ad0c9`;
     - it links the template's own `libqrexec-utils.so.4` and `libvchan-xen.so.1`;
     - the build printed `BUILD_OK`.
4. **Install** (request steps 5 and 6, `163325-install-patched.txt`):
   - Command: `mount --bind /root/qrexec-agent.patched /usr/lib/qubes/qrexec-agent && systemctl restart qubes-qrexec-agent` returned rc 0.
   - `qvm-run --pass-io perf2b2-agentidle 'echo ok'` printed `ok`.
   - The new MainPID 13122 runs the patched binary: `/proc/13122/exe` has sha256 `251ba3fa...`, and `findmnt` shows the bind mount from `/root/qrexec-agent.patched`.
   - The patched agent runs with label `qubes_qrexec_agent_exec_t` in domain `local_login_t`, the same as stock.
   - AVC denials since boot: 1, none mentioning qrexec.
   - Not tested: the uncorrected step (bind-mounting a binary without `chcon`). Whether systemd would refuse it, as finding 2a predicts, was not observed.

## 3. Idle windows (wakeups of the agent's main thread)

| Window | Agent (pid, exe sha256) | Start (dom0 UTC) | `wakeups_60s` (a -> b) | ppoll timeout pointer | qrexec policy decisions in the window | Agent journal in the window | Host sampler | Raw file |
|---|---|---|---|---|---|---|---|---|
| S1 | stock 659, `f99fd87a` | 16:24:22 | **60** (1439 -> 1499) | not read | none | none | 33 samples, 0 foreign | `162420-window-S1-stock.txt` |
| S2 (after the calls of section 4) | stock 659 | 16:27:10 | **64** (3189 -> 3253) | not read | 1: the qube's own `qubes.Notifications` at 16:27:14 (see below) | none | 33, 0 | `162708-window-S2-stock-after-calls.txt` |
| S2b (after C6/B4) | stock 659 | 16:31:15 | **63** (4738 -> 4801) | not read | none | none | 35, 0 | `163112-window-S2b-stock-after-calls2.txt` |
| P1 (after the install) | patched 13122, `251ba3fa` | 16:33:44 | **0** (37 -> 37) | `0x0` | none | none | 36, 0 | `163341-window-P1-patched.txt` |
| P2 (after the calls of section 4) | patched 13122 | 16:38:49 | **0** (2907 -> 2907) | `0x0` | none | none | 35, 0 | `163847-window-P2-patched-after-calls.txt` |
| S3 (stock again, after 120 calls) | stock 21672, `f99fd87a` | 16:47:04 | **60** (857 -> 917) | `0x7ffea62a4300` | none | none | 33, 0 | `164702-window-S3-stock-after-ab1.txt` |
| P3 (patched again, after the ABAB bursts) | patched 32241, `251ba3fa` | 17:00:59 | **0** (1404 -> 1404) | `0x0` | none | none | 33, 0 | `170057-window-P3-patched-after-abab.txt` |

- Every window records `qvm-ls --running` right before and right after the measurement, inside the same locked dom0 call. It was identical in all 7 windows: dom0, perf2b2-agentidle, sys-firewall, sys-net, sys-usb, sys-whonix.
- **S2:** the qube itself made one `qubes.Notifications` call at 16:27:14, when its user session (`user@1000.service`) stopped. That was 10 s after my last call as `user` ended (`162901-diag-notifications.txt`). This was not a foreign event. From S2b on, each window first waits until `user@1000.service` is inactive (`user1000_before=inactive`, `user1000_after=inactive`), then runs the unchanged step-4 measurement.
- **S2b:** no qrexec decision was logged in the window. The 3 wakeups above 60 were not traced; the stock condition (>= 50) holds either way.
- **Patched windows:** the main thread's counter did not move at all, in all three windows.

## 4. qrexec calls: the request's checks, stock vs patched

Raw files: stock `162537-calls-stock.txt`, patched `163512-calls-patched.txt`. Both agents ran the identical command text.

| Check | Stock | Patched |
|---|---|---|
| C1: dom0->qube, `qvm-run --pass-io Q 'echo ok'` (as user) | `ok`, rc 0 | `ok`, rc 0 |
| C2: dom0->qube as root | `ok-root`, rc 0 | `ok-root`, rc 0 |
| C3: qube->dom0, `qrexec-client-vm dom0 qubes.GetDate` (the request's call) | exit 126, `Request refused` | exit 126, `Request refused` |
| C4: qube->dom0, a service without policy | exit 126 | exit 126 |
| C5: incomplete trigger request (connect to the agent's trigger socket, send nothing; `/home/user/trig.py`) | closed by the agent after 5.014 s | closed by the agent after 5.008 s |
| B1: 100 x `qvm-run --pass-io Q true`, `xargs -P 8`, exit-code histogram | `100 0` | `100 0` |
| B2: the same with `-P 20` (request step 7) | `100 0` | `100 0` |
| B3: 200 x `qrexec-client-vm dom0 qubes.GetDate`, `xargs -P 8` (request step 7 with finding 2b), `sort \| uniq -c` | `200 126` | `200 126` (same output; no 124) |

**Why the qube->dom0 calls give 126:** the default policy line `qubes.GetDate * @anyvm @anyvm allow target=dom0` (`/etc/qubes/policy.d/90-default.policy:35`) does not match the literal target `dom0`. The policy daemon logs `denied: no matching rule found`. So the request's qube->dom0 call only tests the refusal path. To test allowed calls that open a data connection, the same call was also run with target `@default`, which is allowed and redirected to dom0. See section 6.

**C5** tests the one time-based path that the patch changes: `expire_trigger_clients()` with TRIGGER_CLIENT_TIMEOUT 5 s. The patched agent still closes an incomplete request on time; its ppoll timeout now ends exactly at the deadline.

## 5. SIGTERM and stop

| Event | Agent that was stopped | "Stopping" -> "Deactivated successfully" (journal of the qube) | Raw file |
|---|---|---|---|
| Dedicated test: patched agent idle for 5 s (State S, in `ppoll` with timeout `0x0`, SigBlk 0 inside ppoll, SigCgt `0x14000` = SIGCHLD + SIGTERM handled), then `systemctl restart qubes-qrexec-agent` | patched 13122 | 16:45:53.243670 -> 16:45:53.247532 (3.9 ms). `restart rc=0 secs=0.396`, `old pid 13122 gone`; a call afterwards printed `ok-after-sigterm-restart` | `164544-sigterm-patched.txt` |
| `umount -l` + restart (switch to stock) | patched 21553 | 16:46:04.743668 -> .750245 (6.6 ms) | `164601-switch-to-stock-1.txt` |
| `umount -l` + restart (switch to stock) | patched 25797 | 16:55:46.826350 -> .829533 (3.2 ms) | `165543-switch-to-stock-R3.txt` |
| Request step 8: `qvm-shutdown --wait --timeout 60 perf2b2-agentidle` | patched 32241 (idle in `ppoll`, timeout `0x0`) | guest console: `[3361.817780] Stopping qubes-qrexec-agent.service` -> `[3362.664367] qubes-qrexec-agent.service: Deactivated successfully` (0.85 s, during the qube's whole shutdown). No stop timeout and no abort. `step8 qvm-shutdown rc=0 secs=9.503589639` | `170204-shutdown-step8.txt` |

- For comparison, stock stops: 9.0 ms (`165349-switch-to-patched-R2.txt`) and 4.9 ms (`165746-switch-to-patched-R4.txt`).
- The unit has `TimeoutStopFailureMode=abort`. An agent that ignored SIGTERM would have shown `State 'stop-sigterm' timed out. Aborting.` after 90 s; that never appeared.

## 6. Allowed qube->dom0 calls: the 124 results, investigated

### 6.1 First observation (before any cleanup)

Allowed calls with target `@default` (stock `162950-calls2-stock.txt`, patched `163639-calls2-patched.txt`):

| | Stock | Patched |
|---|---|---|
| C6: one call | exit 0 | **exit 124** |
| B4: 200 calls, `-P 8` | 199 x 0, 1 x 124 | **192 x 0, 8 x 124** |

These looked worse for the patched agent, so I checked whether the patch causes them (sections 6.2-6.4).

### 6.2 ABAB from the same starting state

**Method:**
- Four rounds in the order stock, patched, stock, patched (R1-R4). Each round runs the same 200 calls as B4: `qrexec-client-vm @default qubes.GetDate`, 8 at a time, each with `timeout 30`, started as user by `/home/user/b4.sh`.
- Same qube, same dom0, nothing else running: the running list is the same in every round, and the host sampler shows 0 foreign activity.
- **Same starting state:** before each round, my qube's leftover vchan entries in xenstore were removed (see 6.4), and each round lists them before and after.
- **Watcher:** during every round, a script in the qube (`/root/watch.sh`) polls `/proc` locally and makes no qrexec call, so it cannot wake the agent. For each `qrexec-client-vm` that is at least 8 s old, it records:
  - the client's open files, current syscall and kernel stack;
  - the agent's state, syscall, kernel stack and open files, plus its main-thread context switches over 3 s.

  It then waits 5 s without any new event, makes one unrelated qrexec call (the "nudge"), and records whether the hung call is released. A lost wakeup in the agent would be released by that next event.

| Round | Agent | Exit codes | Successful calls, ms (min / p50 / p90 / p99 / max) | Allowed decisions in dom0's policy log | Raw file |
|---|---|---|---|---|---|
| R1 | stock 21672 | 199 x 0, **1 x 124** (call 200) | 1694 / 3471 / 4353 / 5165 / 5704 | 204 = 200 + 4 nudges | `165100-abab-R1-stock.txt` |
| R2 | patched 25797 | 199 x 0, 1 x exit 1 (call 115, failed after 538 ms; dom0: `handle_agent_handshake: Invalid daemon MSG_HELLO`) | 1437 / 3345 / 4511 / 5279 / 6751 | 202 = 200 + 2 | `165357-abab-R2-patched.txt` |
| R3 | stock 29196 | 199 x 0, **1 x 124** (call 111) | 1454 / 3063 / 4137 / 4891 / 5160 | 203 = 200 + 3 | `165552-abab-R3-stock.txt` |
| R4 | patched 32241 | 198 x 0, **2 x 124** (calls 111 and 180) | 1387 / 3251 / 4154 / 4773 / 4818 | 205 = 200 + 5 | `165755-abab-R4-patched.txt` |

**Totals:**
- stock: 398 x 0, **2 x 124 out of 400**;
- patched: 397 x 0, **2 x 124 out of 400**, plus 1 fast failure (exit 1, no hang).

The duration distributions are alike. These are nested-lab timings, listed only to compare the two agents.

### 6.3 Where each hung call stopped (stage counts per agent)

In this code, the agent's only part in a qube->dom0 call is to:
- (a) accept the client's request on its trigger socket;
- (b) send it to dom0 (MSG_TRIGGER_SERVICE3);
- (c) forward dom0's reply (MSG_SERVICE_CONNECT) to `qrexec-client-vm`.

After that, `qrexec-client-vm` creates the data vchan as server and waits up to 120 s for dom0 to connect (`handle_data_client()`, `connection_timeout = 120`). dom0 connects as client in `run_qrexec_to_dom0()`.

| Stage where the call hung | Stock | Patched | Evidence |
|---|---|---|---|
| Before (b): dom0 never received the request | 0 | 0 | In every round, the allowed-decision count equals the calls plus the watcher's nudges. |
| In dom0's policy evaluation | 0 | 0 | Every call has an `allowed to dom0` line. |
| Between dom0's reply and (c): the client still waits for the agent | 0 | 0 | Every hung client already had `/dev/xen/gntalloc` and `/dev/xen/evtchn` open: it had the reply and had created its data vchan. |
| Data vchan: dom0 failed to connect | **2** (R1 call 200, R3 call 111) | **2** (R4 calls 111 and 180) | dom0 logged `vchan_timeout.c:61 ... vchan connection error` / `run_qrexec_to_dom0: qrexec connection timeout`, 81-119 ms after the call started. In the qube, the client sat in `ppoll` on its vchan. |
| Released by an unrelated qrexec call ("nudge") | 0 of 2 | 0 of 2 | `RESULT: still hung after the nudge` for each one |

**Agent state during the hangs:**
- The agent was asleep in `ppoll` each time: stock with a timeout pointer, patched with `0x0`.
- Its main thread kept serving the other calls: 4 and 59 context switches in 3 s for the stock hangs, 62 and 40 for the patched hangs.

**Notifications:**
- The watcher also caught 10 hung `qubes.Notifications` calls, 5 with each agent. They come from the qube's notification proxy client, started with the user session of each round.
- All 10 were in the same stage (data vchan, client waiting for dom0), and no nudge released any of them.
- dom0 has no notification daemon in this lab, and its notification-proxy-server panics each time: `Cannot connect to notifcation daemon`.

So no hang was in the agent's part, and none showed the signature of a lost wakeup.

### 6.4 Why the first patched run looked worse

- The failing step is dom0's `libvchan_client_init_async_finish()` (`vchan_timeout.c:61`). That is an immediate connect error, not a timeout. Some failures were preceded by `gnttab: error: mmap failed: Invalid argument`.
- A client that never gets connected exits, or is killed by the test's `timeout 30`, without removing its vchan entry from xenstore.
- At 16:44, with no `qrexec-client-vm` running, my qube had 6 such leftover entries (data ports 513, 514, 515, 522, 523, 529; `164359-diag-xenstore-vchan.txt`).
- dom0 frees the port when the client ends. A later call that gets the same port can then fail at once, and its client is killed 30 s later, so failures repeat.
- The first patched B4 shows exactly that (`164118-diag-b4-patched-124.txt`):
  - all 201 calls were allowed;
  - 9 `vchan connection error` lines and no `vchan connection timeout`;
  - three chains exactly 30 s apart: 16:37:13.685 -> 16:37:43.836 -> 16:38:13.877; 16:37:14.061 -> 16:37:43.972 -> 16:38:14.102; 16:37:35.395 -> 16:38:05.613;
  - the chains start right after C6's own hung client was killed (C6's dom0 error was at 16:36:42.749).
- Earlier errors of the same kind came with the **stock** agent: 16:15:50, before my tests, and 16:30:39, in the stock B4 (`163258-diag-b4-stock-124.txt`).
- After the leftover entries were cleared at 16:46 (`164558-ab-clean-stale.txt`), the stock agent ran 100 parallel + 20 sequential allowed calls with no failure (`164610-ab-stock-1.txt`). ABAB then gave equal rates for both agents.
- The same cascade appears once in R4 (call 180 started at the moment call 111 was killed).

This explanation is my reading of the logs, labelled as such. The per-call port numbers are not logged, so port reuse itself was not observed directly. The facts that do not depend on it are:
- equal hang rates from the same starting state;
- all hangs in the data-vchan stage;
- no hang released by a new event.

### 6.5 Conclusion on the 124s

- They are not caused by the patch.
- The patched agent forwards every reply, and no hang is released by a new event, which a lost wakeup would be.
- The hang rate is the same with the stock agent (2 of 400 each from the same starting state).
- This matches the source reading in the root-session note:
  - the main loop drains all vchan messages after each wakeup;
  - `ppoll_vchan()` checks for data before sleeping;
  - the trigger fds are level-triggered.

## 7. Deviations from the request

1. Qube name `perf2b2-agentidle` instead of `agentidle-test` (the lab's naming rule), and `qrexec_timeout 600` on this throwaway qube.
2. Build: the qube had no internet, so the network build of step 3 could not run. Instead, the source was the same `git am` result (identical tree `3eba2e2e...`), and the build used the template's own gcc with the request's `make` and `install` commands plus finding 2a's `chcon` (section 2).
3. Step 5 ran with `--pass-io`, so its rc was recorded and the restart had finished before `echo ok`.
4. Windows: from S2b on, each window first waits until the qube's `user@1000.service` is inactive (section 3). The measurement itself is the request's step 4. All windows, including S2, are reported.
5. Step 7, finding 2b: `-P 8` for the 200 qube->dom0 calls, judged by the `sort | uniq -c` histogram. The request's `-P 20` dom0->qube burst was also run at `-P 8`.
6. Added checks:
   - C4 (refused service) and C5 (incomplete trigger request);
   - allowed qube->dom0 calls (C6, B4, ABAB, and 100 + 20 calls as root in `164610-ab-stock-1.txt`);
   - `/proc/<pid>/syscall` readings;
   - extra windows S2b, S3 and P3;
   - more SIGTERM stops.
7. Lab accommodation for section 6: my qube's leftover vchan entries in xenstore were removed before rounds (`xenstore-rm`, only under `/local/domain/<this qube>/data/vchan/0/`, nothing in flight).
   - Before R1 this also removed the entries of ports 4713 and 4714, my qube's unused audio vchans.
   - From R2 on, only qrexec data ports 513-1023 were touched.
   - These entries went away with the qube.

## 8. Contamination checks

- **Host sampler** during every measurement and call run: 16 files, `raw/*-host-sampler.txt`, one sample every 2 s.
  - 0 foreign `dom0-exec` processes. All matching processes carried my marker `# perf2b2-agentidle`.
  - 0 connections to the lab's dom0-ssh socket.
  - Samples per file: 33, 44, 33, 40, 35, 36, 42, 62, 35, 25, 33, 66, 52, 51, 61, 33.
- **Host `pgrep`** before and after every dom0 call (in each raw file): only the lab's qemu and my own calls.
- **Running qubes**, before and after each window: always dom0, perf2b2-agentidle, sys-firewall, sys-net, sys-usb, sys-whonix. No foreign perf2b2-* qube appeared at any time.
- **Inside the windows:** no qrexec policy decision, except S2's call from my own qube (section 3).
- No window was contaminated by another session.

## 9. Restore receipts

- **Throwaway qube removed** (`170224-remove-qube.txt`):
  - `qvm-remove rc=0`, `perf2b2 qubes left: 0` (`qvm-ls: no perf2b2 qube`);
  - `perf2b2 LVM volumes: 0`; `xenstore entries mentioning perf2b2: 0`.
- **Template:** nothing in it was bind-mounted, replaced or started. The bind mount, the two RPMs, the build tree and the scripts lived only in the AppVM's root and private volumes, which `qvm-remove` deleted. The guest console also shows the bind mount being unmounted at shutdown (`Unmounted usr-lib-qubes-qrexec\x2dagent.mount`). So there is no template file to compare by sha256.
- **dom0:** no file was written, overlaid or replaced. Every copy went into the qube through `qvm-run` stdin, and no dom0 /tmp file was used.
  - `rpm -V` of qubes-core-qrexec, -dom0 and -libs 4.3.15: `0 differing files` each. Before the run there were no differences either.
- **Services:** qubesd, qubes-qmemman (MainPID 42149, the same as at the start), qubes-qrexec-policy-daemon, xenstored and xenconsoled are `active`.
- **Running qubes:** dom0, sys-firewall, sys-net, sys-usb, sys-whonix, the same set as at the start.
- **Left in dom0:** Qubes' own logs of the removed qube: `/var/log/qubes/qrexec.perf2b2-agentidle.log` (32475 B), `qubesdb.perf2b2-agentidle.log` (39 B) and `/var/log/xen/console/guest-perf2b2-agentidle.log` (830087 B). These are written by Qubes, not overlays, and hold part of the evidence. The 18 log files of earlier lanes' perf2b2 qubes are still there as well.
- **AWS host:** no process of mine left (17:03:33Z: `my leftover processes: 0`). The lab VM is still running (qemu pid 4125789) and was never reset, rebooted or updated.

## 10. Lab observations (not about the PR)

- **No internet for AppVMs:** an AppVM behind sys-firewall cannot reach the internet (TCP connects time out; section 2). Not investigated further, because sys-* qubes are off-limits.
- **Notification calls fail:** dom0 has no notification daemon. Every `qubes.Notifications` call from a qube fails in dom0 (`notification-proxy-server` panics), and the qube's client then waits up to 120 s.
- **Some allowed calls hang:** allowed qube->dom0 calls sometimes fail in dom0's data-vchan connect step (about 0.5% here, with both agents), and the qube-side client then hangs. Leftover vchan entries, and possibly port reuse, make the failures repeat (section 6.4).

  This may be worth an upstream look, independent of this PR. No security impact is claimed or demonstrated.

## 11. Raw files (AWS `lab/raw/`, one per dom0 call)

| Step | Files |
|---|---|
| Preconditions | `160401-probe.txt`, `160443-versions-dom0.txt` |
| Qube creation | `160603-create-start.txt` |
| Qube versions | `160815-versions-qube.txt` |
| Patch copy | `160833-xfer-verify.txt` (+ 3 `*-xfer-0N.txt`) |
| Failed network build | `160935-build-launch.txt`, `161326-build-peek.txt`, `161450-build-diag.txt`, `161533-net-mtu-test.txt`, `161659-net-csum-test.txt`, `161747-build-tools-check.txt`, `build-poll-summary.txt` (+ 12 `*-build-poll.txt`) |
| Offline build | `*-xfer2-NNN.txt` (79), `162347-build2-offline.txt`, `162415-pre-S1-state.txt`; host side `lab/build-src/` (`git-log.txt`, `ls-remote.txt`, `FILES.sha256`), `lab/xfer2/SHA256SUMS` |
| Windows | `162420-window-S1-stock.txt`, `162708-window-S2-stock-after-calls.txt`, `163112-window-S2b-stock-after-calls2.txt`, `163341-window-P1-patched.txt`, `163847-window-P2-patched-after-calls.txt`, `164702-window-S3-stock-after-ab1.txt`, `170057-window-P3-patched-after-abab.txt` |
| Calls | `162537-calls-stock.txt`, `163512-calls-patched.txt`, `162950-calls2-stock.txt`, `163639-calls2-patched.txt`, `161249-write-trig.txt` (C5 helper) |
| Install | `163325-install-patched.txt` |
| Diagnosis | `162901-diag-notifications.txt`, `163258-diag-b4-stock-124.txt`, `164118-diag-b4-patched-124.txt`, `164359-diag-xenstore-vchan.txt` |
| SIGTERM | `164544-sigterm-patched.txt`, `164601-switch-to-stock-1.txt`, `165349-switch-to-patched-R2.txt`, `165543-switch-to-stock-R3.txt`, `165746-switch-to-patched-R4.txt` |
| ABAB | `164558-ab-clean-stale.txt`, `164610-ab-stock-1.txt`, `165053-write-abab-scripts.txt`, `165100-abab-R1-stock.txt`, `165357-abab-R2-patched.txt`, `165552-abab-R3-stock.txt`, `165755-abab-R4-patched.txt` |
| Shutdown and removal | `170204-shutdown-step8.txt`, `170224-remove-qube.txt` |
| Host samplers | `*-host-sampler.txt` (16) |
| Freshness | `lab/freshness/` (`newest.txt`, `fetched-at.txt`, repo metadata) |
| Wrapper scripts | `lab/d0.sh`, `lab/window.sh`, `lab/sampler.sh`, `lab/poll-build.sh`, `lab/xfer-bundle.sh` |

## 12. Claims table

| Claim | Raw file | Line |
|---|---|---|
| Stock agent wakes 60 times in 60 s when idle | `162420-window-S1-stock.txt` | `pid=659 wakeups_60s=60` |
| Stock, other windows | `162708-...`, `163112-...`, `164702-...` | `pid=659 wakeups_60s=64`, `pid=659 wakeups_60s=63`, `pid=21672 wakeups_60s=60` |
| Patched agent does not wake when idle | `163341-...`, `163847-...`, `170057-...` | `pid=13122 wakeups_60s=0` (twice), `pid=32241 wakeups_60s=0` |
| Patched agent waits without a timeout; stock with one | `163341-window-P1-patched.txt`; `163325-install-patched.txt` | `syscall=271 0x7ffd3b53b350 0x2 0x0`; `idle_syscall=271 0x7ffc8f1b8ac0 0x2 0x7ffc8f1b8830` |
| Patched binary is the one running | `163325-install-patched.txt` | `251ba3fa...  /proc/13122/exe` and the `findmnt` line |
| Same tree as the lane's release4.3 commit | `lab/build-src/git-log.txt` | `TREE_MATCH_R43 3eba2e2e87c6563e2c3138f75e0f055fd5c32aa4` |
| Build in the qube, SELinux label applied | `162347-build2-offline.txt` | `qubes_qrexec_agent_exec_t:s0 /root/qrexec-agent.patched`, `Enforcing`, `BUILD_OK` |
| The request's 200-call run, same histogram | `162537-calls-stock.txt`, `163512-calls-patched.txt` | `200 126` in both |
| Bursts dom0->qube | same files | `100 0` (B1, B2) in both |
| Incomplete trigger request still expires | same files | `closed by agent after 5.014 s` / `after 5.008 s` |
| SIGTERM stops the idle patched agent | `164544-sigterm-patched.txt` | `restart rc=0 secs=0.396`, `Deactivated successfully` at 16:45:53.247532 |
| Step 8 | `170204-shutdown-step8.txt` | `step8 qvm-shutdown rc=0 secs=9.503589639` |
| ABAB hang rates | `165100-...`, `165357-...`, `165552-...`, `165755-...` | `1 124`; `1 1`; `1 124`; `2 124` |
| All triggers reached dom0 and were allowed | same files | `policy: allowed GetDate decisions since ...: 204 / 202 / 203 / 205` |
| Hung calls are past the agent's part, not released by a new event | same files | `STAGE: after-forward ...`, `RESULT: still hung after the nudge ...` |
| Qube removed, nothing left | `170224-remove-qube.txt` | `qvm-remove rc=0`, `perf2b2 qubes left: 0`, `perf2b2 LVM volumes: 0`, `0 differing files` |

## Process notes

- The session's JavaScript kernel restarted during R3, because a cell hit its own time limit. R3 kept running on the AWS host under the hvc1 lock, and its raw file is complete (`### rc=0`). R4 used the identical command text, taken from R3's raw file.
- Two first versions of the ABAB scripts were stopped by my own pre-send check (a `!` character, which dom0's interactive console could expand). They never reached the lab.
