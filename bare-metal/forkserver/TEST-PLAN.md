# Test plan: does starting the qrexec fork server early make Qubes apps open sooner?

**Bottom line.** This kit measures one qube-side change on a bare-metal Qubes OS R4.3.2 machine. The change starts the qrexec fork server (the helper that launches apps sent from dom0) before the slow autostart step. The kit answers three questions, stock against patched, in interleaved rounds:

- (a) Does the first app in a freshly started qube open sooner?
- (b) Does first use of a preloaded disposable get faster or slower? Does autostart work now run during that first use?
- (c) Does qube start time change?

The change is `qubes-gui-agent-linux` patch `0001-Start-qrexec-fork-server-before-processing-autostart.patch`. It adds a foreground `qrexec-fork-server` call to `/usr/bin/qubes-session` and `NotShowIn=X-QUBES;` to the fork server's autostart entry.

## 1. What the earlier review found, and what changes on R4.3.2

The review measured the "0.5 s" on real hardware, once (n=1), from one boot's journal. The fork server socket appeared 0.50 s after `qubes-graphical-session.target`. `qubes.StartApp` ran 0.18 s after that. A nested lab showed the same order: socket 1.35-1.90 s after the target before the fix, 0.02-0.03 s after. Lab durations are not usable.

Its concern for preloaded disposables was this: dom0 pauses a preload as soon as `qubes.WaitForSession` returns. With the fix, that wait returns before autostart has run, so the autostart work would move into the first use.

**Source check for this kit (2026-12-10):** that concern describes upstream `main`, not R4.3.2.

| Component on R4.3.2 | Version | Behaviour |
|---|---|---|
| dom0 `qubes-core-dom0` (current and current-testing) | 4.3.53 (`release4.3` head, 16d5a733) | A preload is paused once `qubes.WaitForRunningSystem` returns. dom0 does not wait for `qubes.WaitForSession`. |
| dom0 `qvm-start-daemon` (core-admin-client 4.3.36) | 4.3.36 | No GUI daemon for a preload until it is used (late GUI daemon, core-admin-client 9c32984; the matching dom0 change is core-admin 212b148e). |
| qube `qubes-gui-agent` (fc44 current and current-testing) | 4.3.21 | The agent waits for the GUI daemon before it starts Xorg (`vmside.c`: `libvchan_wait()`, then the handshake, then Xorg). |

So on R4.3.2 a preload is most likely paused **before its X session starts**, in both arms. Xorg, `qubes-session`, autostart and the fork server then all run at first use. The patch should then save time at first use, as in (a), instead of costing time.

The concern does apply to `main`/Qubes 4.4. There, core-admin 83769864 ("Wait for user session for preloaded disposables") also waits for `qubes.WaitForSession`. It does so when the qube's gui-agent announces `supported-feature.late-gui-daemon` (gui-agent 61f1606, v4.4.x). The kit does not assume either regime. Every preload run records whether the session target was reached before the pause (`session_before_pause`).

## 2. Set-up (scripts: `kit/10-setup.sh`, `kit/dom0/p2f-setup-dom0.sh`)

`fedora-44-xfce` is cloned twice. The original is never started or changed; restore checks its prefs, features and root volume info.

| Qube | Arm A (stock) | Arm B (patched) |
|---|---|---|
| Template clone | `p2f-tpl-a`: stock files, checked by sha256 | `p2f-tpl-b`: the two patched files |
| AppVM, for (a) and (c) | `p2f-app-a` | `p2f-app-b` |
| Disposable template with `preload-dispvm-max=1`, for (b) | `p2f-dvm-a` | `p2f-dvm-b` |
| Disposable template without preloading | `p2f-cold-a` | `p2f-cold-b` |

- Arms differ only in `/usr/bin/qubes-session` and `/etc/xdg/autostart/qubes-qrexec-fork-server.desktop`. Expected sha256 for 4.3.21: stock `4d618694...` and `8a815a54...`, patched `c5714b0a...` and `ba54109a...` (full values in `build/version.env`). The installer refuses a template whose stock files match no overlay.
- Both arms get the same tracing. Wrappers around `qubes.WaitForSession`, `qubes.WaitForRunningSystem` and `qubes-session-autostart` append one line each at start and end to `/run/perf2fork/trace.log`, using the guest uptime clock. The probe app `perf2fork-probe` logs when its command runs, then starts `xfce4-terminal --disable-server`. `NO_TRACE=1` skips the wrappers.
- Qubes have no netvm (`NETVM=""`), 2 vCPUs and 400/4000 MB. Each AppVM and disposable template boots once and opens the probe once before any measurement. This fills the home directory and proves the probe window reaches dom0.
- Preloading uses the 4.3 mechanism: feature `preload-dispvm-max` on the disposable template. qubesd lists ready preloads in its feature `preload-dispvm`. Each preload gets `preload-dispvm-completed` and is paused.

## 3. What is measured (scripts: `kit/20-measure.sh`, `kit/dom0/p2f-round.sh`)

All dom0 times come from bash `$EPOCHREALTIME` in dom0. "Window mapped" is the X `MapNotify` on dom0's X server for a window whose `_QUBES_VMNAME` matches the qube (`kit/dom0/p2f-xwatch.py`). Guest times use the qube's uptime clock and are compared only with each other.

| Scenario | One run | dom0 metrics | Guest metrics |
|---|---|---|---|
| `appvm` | Halted `p2f-app-X`: `qvm-start`, then right away `qvm-run --service p2f-app-X qubes.StartApp+perf2fork-probe` (the menu's call) | `start_s` = qvm-start duration (c). `qvmrun_s` = until qvm-run returns, which is after its `qubes.WaitForSession`. **`app_s` = qvm-run to window mapped (a).** `total_s` = qvm-start to window. | session target to fork server, session target to probe, probe to autostart done, first WaitForSession done to autostart done |
| `preload` | Wait until `p2f-dvm-X` has a completed, paused preload and the host is idle. Run `qvm-run --dispvm=p2f-dvm-X --service qubes.StartApp+perf2fork-probe`, close the app, wait for the refill. | **`first_use_s` = request to window mapped (b).** `refill_s` = request to new preload ready. `paused_s` comes from qubesd events. | the same, plus `session_before_pause`, unpause to autostart done, autostart still running when the probe started |
| `cold` | Same request against `p2f-cold-X`, so a fresh disposable boots | `first_use_s` | same as `appvm` |

Before each run: the previous qube is shut down, then `SETTLE_MIN` (3 s). The kit then waits until the whole host is idle. Idle means at most 10 % busy over two 1 s windows, measured from `xl list` CPU time across all domains, with a 120 s cap. Busy % and timeouts are recorded.

Order: `ROUNDS=10` per scenario, A then B in each round (`ORDER=ABAB`; `ORDER=ABBA` alternates the first arm). That is 20 runs per scenario, at roughly 20-30 s per run. Expect about 30-60 minutes for all three scenarios, plus about 10 minutes of set-up.

## 4. Pass/fail criteria (implemented in `analysis/analyze.py`)

A run counts only if: the probe window was seen; guest data came back; the guest's two files match its arm; exactly one fork server runs; and, for `preload`, a preloaded disposable was actually used. Other runs are listed as excluded with the reason. Comparisons use per-round paired differences d = B - A. The median of d is reported with min..max and the count of rounds where B was lower.

| Check | PASS | FAIL | Otherwise |
|---|---|---|---|
| V1 (a) `appvm` `app_s` | ≥ 8 pairs, median d ≤ -0.20 s, B faster in ≥ 80 % of pairs | median d ≥ 0, or B faster in ≤ half the pairs | INCONCLUSIVE |
| V2 (b) `preload` `first_use_s` | median d ≤ +0.05 s (labelled "gain" if ≤ -0.20 s with B faster in ≥ 80 %) | median d ≥ +0.10 s and B slower in ≥ 80 % (regression) | INCONCLUSIVE |
| V3 (c) `appvm` `start_s` | abs(median d) ≤ 0.10 s | - | DIFFERENT: investigate |
| V4 `cold` `first_use_s` | as V1 | as V1 | INCONCLUSIVE |
| M1 mechanism (gate for V1 and V4) | A: median session target to fork server ≥ 0.20 s; B: ≤ 0.10 s in ≥ 90 % of runs | otherwise: V1/V4 cannot be credited to the change | - |
| M4 signals | no fork server ignores SIGINT or SIGQUIT | any run where one does | - |

**Decision for a 4.3 performance claim:** V1, M1, M4 and V3 pass and V2 does not fail. If V2 fails, report the regression with its preload regime numbers and do not claim a net gain for disposables.

## 5. What a result can and cannot claim

It can claim:

- On this machine, with the recorded dom0 and template versions, the time from request to first window changed by the measured median paired difference. That applies to fresh `fedora-44-xfce` AppVMs and disposables without network, with n pairs and the min..max given.
- Whether the patched session starts the fork server right after the session target (M1). It also gives the share of preload runs where the session started before the pause, which separates the R4.3 regime from the 4.4 one.

It cannot claim:

- Anything about `main`/Qubes 4.4 preloads (core-admin 83769864 plus gui-agent 61f1606), unless the preload runs show `session_before_pause` in most runs. Without that, the review's preload concern stays untested.
- Other hardware, other load, other templates (Debian, Whonix, minimal), GuiVM sessions, qubes with a netvm, or users with extra autostart entries.
- Effects smaller than about 0.1 s. With 10 pairs the test is built to detect the expected ~0.5 s, not small differences.
- Anything about security beyond fork server count and signal mask. The change's safety argument rests on the earlier source review and harness, not on this test.
- Exact absolute times. Tracing adds a few milliseconds to both arms, and dom0 times include starting the GUI daemon.

The evidence tier of a completed run is "REAL HW A/B (installed system)". The dry runs in `dryrun/` are container-level checks only and say nothing about timings.

## 6. Restore (`kit/90-restore.sh`)

Restore removes preloads and disposables based on `p2f-dvm-*` or `p2f-cold-*`. It then removes the `p2f-*` qubes, but only those that carry the `perf2fork` tag. It compares `fedora-44-xfce` prefs, features and root volume info with the preflight snapshot, and prints `RESTORE: OK` or a diff. `--purge` also deletes `/root/perf2fork` in dom0, after copying it back.
