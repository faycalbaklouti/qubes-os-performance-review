# Live lab run for QubesOS/qubes-desktop-linux-common#83 (skip menu updates for auto-cleanup disposables)

This is the raw record of the run that the PR body cites as "Live check on Qubes 4.3 (dom0 journal, nested test
system)". It ran on 2026-12-09 in the nested Qubes OS 4.3.2 lab (KVM on an AWS host, Xen 4.19.6 inside), with
qubes-desktop-linux-common 4.3.1 and qubes-core-dom0 4.3.53.

- Code tested: `dom0-in/qubesappmenusext-__init__.py.r1-release4.3`, the PR change applied to the release4.3 extension
  that this dom0 runs. `r1-vs-stock.diff` shows its `+`/`-` lines; they are identical to the
  `qubesappmenusext/__init__.py` hunk of the PR head `9428ee944545` (checked 2026-12-12).
- Stock extension: the auto-cleanup disposable logged 2 `Updating appmenus` lines and 1 `Removing appmenus` line. With
  the change: the `Removing` line only. A named disposable logged 3 calls both times, and qubesd logged 0 tracebacks
  (`dom0-out/live-check.out`, `raw/171717-W1.txt`).
- Functional check only; no timing is claimed.

Below is the lab node's full record, unchanged except that a `lab2/X` path in it is `X` in this folder.

---

# appmenus lane: lab results 2 (live check of the one-commit change)

**Result: PASS.** The one live check requested in `appmenus/HANDOFF.md`, section "Pending live result" ("Live check request for the one-commit change"), ran in one clean window (W1, dom0 time 2026-12-09 17:17:19-17:20:36 UTC) on the shared nested Qubes OS 4.3.2 lab:

- With the installed (stock 4.3) extension, the auto-cleanup disposable `disp8276` was created, started and stopped. It logged 3 app-menu calls: 2 `Updating` and 1 `Removing`.
- With `qubesappmenusext-__init__.py.r1-release4.3` installed, the auto-cleanup disposable `disp4664` logged 1 call, `Removing appmenus for 'disp4664'`, and no `Updating` line.
- The named disposable (the control) logged 3 calls in both phases.
- qubesd logged 0 tracebacks while the file was installed.
- The script printed `RESTORED: yes`, and this node's own sha256 read-back after the restore is the stock `43514622...`.

Afterwards:

- The installed extension and its bytecode match the RPM again (`rpm -V` rc 0).
- Every qube this node created is gone.
- The dom0 services are active.

The values the HANDOFF's live sentence uses are, as observed: before, 2 `Updating` and 1 `Removing` for one disposable; with the change, the `Removing` line only; the named disposable, 3 calls both times.

Paths are on the AWS host and relative to `/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/appmenus/` unless they start with `/`. Each dom0 call is logged in `lab2/raw/<HHMMSS>-<name>.txt` with the command, output, rc, and host UTC start and end. The logger is `lab2/d0.sh`. It runs `/srv/qubes-lab/scripts/dom0-exec-locked.sh` (hvc1 console, flock on `/srv/qubes-lab/vm/hvc1.lock`) under `ulimit -v 8000000`. The lab scripts were read, not changed. "Line N" means line N of the named file as `grep -n` counts it.

## The request

- Source: `appmenus/HANDOFF.md`, section `### Pending live result` (lines 507-535). The file has the same sha256 on AWS and locally: `70366888d56d9be193914a737f8106328c17ab9d1ac296d94d3732671a7151a3`.
- Not run: the round-0 `## Live check request`, which installs the superseded two-commit file (`...patched`, `258ddf33...`).
- The reviews ask for no extra observable for this check:
  - `review-fable.md` F5 gives the same pass rule as the HANDOFF section.
  - Fable's F1 probe (`qvm-sync-appmenus`) is for the two-commit file. It was not run.
  - `review-gemini.md` reviewed the two-commit version.

### Files

They were copied from `appmenus/live/` to `lab2/dom0-in/`. They went into dom0 `/home/user/appmenus-live/` as one tar+base64 bundle, `lab2/dom0-in.tgz` (sha256 `8b46bc1b5024214fd3bb7ad42176410fe6ccad921fedc985c3ac4227ba1327f6`), in two chunks. dom0 printed the same sha256 for both chunks and the bundle (`lab2/raw/171651-stage-1.txt`, `171654-stage-2.txt`, `171657-stage-3.txt`).

| file | sha256 | note |
|---|---|---|
| `live-check.sh` | `fad50631f4cbf3a47ea0f833b4fa0ec7124c4789bab15fee8cc6518ed52733ce` | the full hash in HANDOFF line 257 |
| `qubesappmenusext-__init__.py.r1-release4.3` | `8c395e4c2157956c732d1db88c500c7a7b4d556fad6a0187a2f8a11f8d50d2cc` | HANDOFF line 514; `diff -u` against the stock release4.3 file is `lab2/r1-vs-stock.diff` (63 lines) |
| `live-check-perf2b2.sh` | `52a9bf7220282df39197a0544d90c78cd7f4ba2687fc6782591bfd580fcb6ac0` | `live-check.sh` with one line changed (below); byte-identical to round 0's copy |

All three sha256 values were read again inside the window (`lab2/raw/171717-W1.txt` lines 24-26 and 33).

### Lab adaptations (the same as round 0, per the request)

1. **Control qube names.** `diff live-check.sh live-check-perf2b2.sh` shows only this change:

   ```text
   44c44
   <     ctl=am-ctl-$phase
   ---
   >     ctl=perf2b2-am-ctl-$phase
   ```

2. **How the script was started.** It ran as `user` through `runuser -l user -c '...'` from dom0 root's console, with stdin from `/dev/null` and `SYSTEMD_PAGER=cat PAGER=cat`. The commands inside are the request's: `cd /home/user/appmenus-live`, `sha256sum ...`, then `bash live-check-perf2b2.sh ./qubesappmenusext-__init__.py.r1-release4.3 default-dvm 2>&1 | tee live-check.out`.
3. **qrexec_timeout.** Not changed: `qvm-start exit 0` in both phases (W1 lines 40 and 53).

### Command

The whole window was one locked dom0 call, `lab2/cmds/W1.cmd` (sha256 `c8068d76602b58da6fe1c489c8e1aa9088555055d07ce25fd7ee8eed5d7abe6c`). It was started on the host, detached with `setsid -f`, by `lab2/window.sh W1 5400 lab2/cmds/W1.cmd`:

```bash
: perf2b2-appmenus-lab2 W1 window
export SYSTEMD_PAGER=cat PAGER=cat
echo "T0=$(date +%s)" > /tmp/perf2b2-appmenus-lab2/window.env
echo "### window_start_utc=$(date -u +%FT%T.%3NZ) $(cat /tmp/perf2b2-appmenus-lab2/window.env)"
echo "### who (before)"; who
echo "### qvm-ls --running (before)"; qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null 2>&1
runuser -l user -c 'export SYSTEMD_PAGER=cat PAGER=cat; cd /home/user/appmenus-live && sha256sum live-check.sh live-check-perf2b2.sh qubesappmenusext-__init__.py.r1-release4.3 && bash live-check-perf2b2.sh ./qubesappmenusext-__init__.py.r1-release4.3 default-dvm 2>&1 | tee live-check.out; echo "### pipeline rc=${PIPESTATUS[0]}"' < /dev/null
echo "### qvm-ls --running (after)"; qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null 2>&1
echo "### who (after)"; who
echo "T1=$(date +%s)" >> /tmp/perf2b2-appmenus-lab2/window.env
echo "### window_end_utc=$(date -u +%FT%T.%3NZ) $(tr '\n' ' ' < /tmp/perf2b2-appmenus-lab2/window.env)"
```

### Raw outputs

- `lab2/raw/171717-W1.txt` (sha256 `8b61f99c6247f1995ca4442375147e44c863a24305df3acf230b01dcb3520300`): everything dom0 printed in the window.
- `lab2/dom0-out/`: copied out of dom0 after the window as `lab2/dom0-out.tgz`. Its sha256 `d4f10b250f7a00d666835e3193c8ecf010f6e1f26904ffc7a2169eb97656b2a1` is the same in dom0 and on the host, and `sha256sum -c SHA256SUMS` is OK for all 15 files (`lab2/raw/172136-P2.txt`; decoder `lab2/decode-out.sh`). Contents:
  - `live-check.out`: the script's own `tee` file
  - `qubesd-journal-window.txt`: `journalctl -u qubesd` for T0..T1, 1542 lines
  - `sessions-window.txt`: sudo, sshd, su, login and runuser journal lines in the window
  - `qrexec-policy-window.txt`
  - `qube-logs/`: qrexec, qubesdb, console and libxl logs of `disp8276` and `disp4664`
  - `menu-files/`: the two menu files the control qubes left (see the restore receipts)
- `lab2/win-W1/`: host `pgrep` before and after, the 1-second host sampler (`host-sampler.txt`, 1162 lines, sha256 `75de4c7097457a2bd86a3c0f0521c1d526695c1619d22d9d919d3f7ec931e938`), and `status`.

### Script output, verbatim (`lab2/raw/171717-W1.txt` lines 38-66)

```text
### phase stock
stock: disposable disp8276 auto_cleanup=True
stock: qvm-start exit 0
stock: qvm-shutdown exit 0
stock: qvm-create perf2b2-am-ctl-stock exit 0
stock: qvm-remove perf2b2-am-ctl-stock exit 0
2026-12-09T17:17:22+00:00 dom0 qubesd[297825]: INFO: Updating appmenus for 'disp8276' in 'dom0'
2026-12-09T17:17:22+00:00 dom0 qubesd[297825]: INFO: Updating appmenus for 'disp8276' in 'dom0'
2026-12-09T17:18:41+00:00 dom0 qubesd[297825]: INFO: Removing appmenus for 'disp8276' in 'dom0'
2026-12-09T17:18:42+00:00 dom0 qubesd[297825]: INFO: Updating appmenus for 'perf2b2-am-ctl-stock' in 'dom0'
2026-12-09T17:18:42+00:00 dom0 qubesd[297825]: INFO: Updating appmenus for 'perf2b2-am-ctl-stock' in 'dom0'
2026-12-09T17:18:45+00:00 dom0 qubesd[297825]: INFO: Removing appmenus for 'perf2b2-am-ctl-stock' in 'dom0'
RESULT stock disposable=disp8276 calls=3 control=perf2b2-am-ctl-stock calls=3
### phase patched
patched: disposable disp4664 auto_cleanup=True
patched: qvm-start exit 0
patched: qvm-shutdown exit 0
patched: qvm-create perf2b2-am-ctl-patched exit 0
patched: qvm-remove perf2b2-am-ctl-patched exit 0
2026-12-09T17:20:11+00:00 dom0 qubesd[1138639]: INFO: Removing appmenus for 'disp4664' in 'dom0'
2026-12-09T17:20:12+00:00 dom0 qubesd[1138639]: INFO: Updating appmenus for 'perf2b2-am-ctl-patched' in 'dom0'
2026-12-09T17:20:12+00:00 dom0 qubesd[1138639]: INFO: Updating appmenus for 'perf2b2-am-ctl-patched' in 'dom0'
2026-12-09T17:20:15+00:00 dom0 qubesd[1138639]: INFO: Removing appmenus for 'perf2b2-am-ctl-patched' in 'dom0'
RESULT patched disposable=disp4664 calls=1 control=perf2b2-am-ctl-patched calls=3
### qubesd tracebacks while the patched file was installed: 0
### restore
restored sha256 43514622494ae967230165cf2bc256ecfbfcc3612ebac8b7bcf506b88bbfbbf5 (stock 43514622494ae967230165cf2bc256ecfbfcc3612ebac8b7bcf506b88bbfbbf5)
RESTORED: yes
### pipeline rc=0
```

Before the phases, the script printed (W1 lines 28-37):

- `qubes-desktop-linux-common-4.3.1-1.fc41.noarch`, `qubes-core-dom0-4.3.53-1.fc41.noarch`, `qubes-core-admin-client-4.3.36-1.fc41.noarch`
- the installed extension's sha256 `43514622...` and the r1 file's `8c395e4c...`
- for `default-dvm`: `True` (template_for_dispvms), `dom0` (guivm), and `menu-items       qubes-run-terminal.desktop org.mozilla.firefox.desktop`, with no `preload-dispvm-max` line
- no `PRECONDITION FAILED`

### Result against the requested observable

| PASS rule (HANDOFF, "Pending live result") | observed | result |
|---|---|---|
| `RESULT stock disposable=<d1> calls=3`, with journal lines showing 2x `Updating appmenus for '<d1>'` and 1x `Removing` | W1 line 50: `RESULT stock disposable=disp8276 calls=3 ...`. W1 lines 44-45: `Updating appmenus for 'disp8276'` twice; line 46: `Removing appmenus for 'disp8276'`. Journal file lines 2, 3, 15. | PASS |
| `RESULT patched disposable=<d2> calls=1`, the one journal line for `<d2>` being `Removing appmenus for '<d2>'` (no `Updating`) | W1 line 61: `RESULT patched disposable=disp4664 calls=1 ...`. W1 line 57 (journal file line 785): `Removing appmenus for 'disp4664' in 'dom0'`. The per-qube counts over the whole window (`lab2/raw/172109-P1.txt` lines 61-67) have no `Updating` line for `disp4664`. | PASS |
| `control=... calls=3` in both phases | W1 line 50: `control=perf2b2-am-ctl-stock calls=3`; line 61: `control=perf2b2-am-ctl-patched calls=3` | PASS |
| `qubesd tracebacks while the patched file was installed: 0` | W1 line 62. Also: 0 `Traceback` in the qubesd journal for T0..T1 (P1 line 54) and from T1 to 17:22:36 (`lab2/raw/172234-P5.txt` line 20) | PASS |
| `RESTORED: yes`, and this node's own sha256 read-back equal to the stock 4.3 file `43514622...` | W1 line 65; line 64 shows restored = stock. Own read-back: `43514622494ae967230165cf2bc256ecfbfcc3612ebac8b7bcf506b88bbfbbf5` at 17:21:12 (P1 line 29) and at 17:22:03 (`lab2/raw/172201-P4.txt` line 27) | PASS |
| also FAIL if qubesd does not come back, or on `PRECONDITION FAILED` | neither happened: no `PRECONDITION FAILED` and no "did not come back" message; `### pipeline rc=0` (W1 line 66); qubesd started again at 17:18:58 and 17:20:35 (journal file lines 775, 1542) | not triggered |

**Overall: PASS.**

### Journal lines behind the counts (`lab2/dom0-out/qubesd-journal-window.txt`)

- **Stock phase (qubesd pid 297825):**
  - `disp8276`: `Updating` twice at 17:17:22 (lines 2-3), `Removing` at 17:18:41 (line 15).
  - Control: `Updating` twice (lines 18-19), `Removing` once (line 29).
- **First restart:** qubesd restarted with the r1 file at 17:18:56-17:18:58 (lines 36, 38, 292, 293, 774, 775).
- **Patched phase (qubesd pid 1138639):**
  - `disp4664`: one app-menu line, `Removing` at 17:20:11 (line 785).
  - Control: `Updating` twice (lines 788-789), `Removing` once (line 799).
- **Second restart:** qubesd restarted with the stock file at 17:20:33-17:20:35 (lines 806, 808, 1051, 1052, 1541, 1542).
- **Lifecycle:** both disposables were created, started and removed.
  - `disp8276`: `Creating directory` 17:17:22 (line 1), `Starting qube` 17:17:23 (line 8), `Activating qube` 17:17:26 (line 13), `Removing volume ...` 17:18:43 (lines 23-26).
  - `disp4664`: `Creating directory` and `Starting qube` 17:18:58 (lines 776-777), `Activating qube` 17:19:01 (line 782), `Removing volume ...` 17:20:13 (lines 793-796).
  - The control qubes were created and removed: lines 17 and 32-35 (stock), lines 787 and 802-805 (patched).

## dom0 package versions and pending updates

From `lab2/raw/171219-precheck.txt` (17:12 UTC) and the script's own `rpm -q` (W1 lines 28-30):

- **The two requested packages:**
  - `qubes-desktop-linux-common-4.3.1-1.fc41` (precheck line 36). It owns `/usr/lib/python3.13/site-packages/qubesappmenusext/__init__.py` (line 64).
  - `qubes-core-dom0-4.3.53-1.fc41` (line 37).
- **Other packages:** `qubes-core-admin-client-4.3.36-1.fc41`, `python3-qubesadmin-4.3.36-1.fc41`, `qubes-core-dom0-linux-4.3.26-1.fc41`, `qubes-core-qrexec-dom0-4.3.15-1.fc41`, `qubes-utils-4.3.19-1.fc41`, `xen-4.19.6-7.fc41`, `xen-hypervisor-4.19.6-7.fc41`, `python3-3.13.9-1.fc41`.
- **System:** Qubes release 4.3.2 (R4.3); running kernel 6.18.64-1.qubes.fc41.x86_64; `xl info` gives Xen 4.19.6 with cc_compile_date `Fri Dec  4 04:44:15 UTC 2026`. The newest rpm transaction is 2026-12-09 12:36 UTC (xen 4.19.6-7, qubes-gui/audio 4.3.20; precheck line 54 ff.).

Pending updates (check only, nothing installed; dom0's repo configuration was not changed):

| check | output | rc | raw |
|---|---|---|---|
| `qubes-dom0-update --check-only` (enabled repository: qubes-dom0-current) | `No dom0 updates available` | `check rc=0` | `lab2/raw/171309-F1.txt` lines 26-27 |
| `qubes-dom0-update --check-only --enablerepo=qubes-dom0-security-testing` | `No dom0 updates available`; the security-testing repository was loaded (line 18) | `check rc=0` | `lab2/raw/171428-F2.txt` lines 23-24 |

- `/etc/yum.repos.d/qubes-dom0.repo` still has qubes-dom0-current enabled, and current-testing, security-testing and unstable disabled (F2 lines 33-39).
- dom0's features were the same before and after the two checks (F1 lines 12-16, F2 lines 26-30).
- So at 17:14-17:15 UTC, dom0 had no pending updates from current or security-testing.
- The template package versions (`fedora-44-xfce`, the template of `default-dvm`) were not checked by this node.

The disposable template and global settings (precheck lines 129-146):

- **`default-dvm`:** an AppVM on `fedora-44-xfce`, with `template_for_dispvms` True, `guivm` dom0, `qrexec_timeout` 120 and `netvm` sys-firewall. Its features are `menu-items` (`qubes-run-terminal.desktop org.mozilla.firefox.desktop`) and `appmenus-dispvm 1`; it has no `preload-dispvm-max`.
- **Global settings:** `default_dispvm` is empty. dom0 has the features `preload-dispvm-max 1` and `preload-dispvm-threshold 1500`; they were there before this node and were not changed.

## Preconditions

| precondition | observed | raw |
|---|---|---|
| dom0 answers through `dom0-exec-locked.sh` within 3 minutes | `DOM0_LIVE_OK` (line 6); the call took 2.4 s (host 17:11:50.616-17:11:52.998, line 12) | `lab2/raw/171150-probe.txt` |
| stock services active | `qubesd`, `qubes-qmemman`, `qubes-qrexec-policy-daemon`, `xenstored`, `xenconsoled`: `active` (lines 74-78). `qubesd` and `qmemmand` run without PYTHONPATH (lines 88-89). | precheck |
| no foreign `perf2b2-*` qubes | `none` for `perf2b2*`/`disp[0-9]*` names (line 121) | precheck |
| extension is stock | sha256 `43514622...` (line 66); `rpm -V qubes-desktop-linux-common` rc 0 (line 72) | precheck |
| names the check uses are free | `am-ctl-stock`, `am-ctl-patched`, `perf2b2-am-ctl-stock`, `perf2b2-am-ctl-patched`: `non-existent!` (lines 148-151) | precheck |
| no leftover work paths | `/root/qubesappmenusext-__init__.py.stock`, `/home/user/appmenus-live`, `/tmp/perf2b2-appmenus-lab2`: `No such file or directory` | precheck |
| qubesd errors before the run | `qubesd tracebacks since boot: 0` (line 297) | precheck |

## Contamination check

Before and after each window, this node recorded `qvm-ls --running` in dom0 and the host's `pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes"`. A sampler on the host also listed, once a second, every process whose command line matches `dom0-exec`, `dom0-ssh`, `hvc1.sock` or the lab VM's qemu. Each of this node's dom0 commands starts with the tag `perf2b2-appmenus-lab2`, so a `dom0-exec`, `dom0-ssh` or `hvc1.sock` process without that tag (other than the lab VM's qemu) counts as foreign.

| window | host UTC | `qvm-ls --running` before / after | foreign lines in the sampler | status |
|---|---|---|---|---|
| F1, update check (not a measurement) | 17:13:09-17:14:27 | not taken / not taken | 0 of 460 (`lab2/win-F1/`) | clean |
| F2, update check (not a measurement) | 17:14:28-17:15:55 | not taken / dom0, sys-firewall, sys-net, sys-usb, sys-whonix (F2 lines 40-44) | 0 of 514 (`lab2/win-F2/`) | clean |
| **W1, live check** | host call 17:17:17.593-17:20:36.342; dom0 17:17:19.928-17:20:36.287 (T0 1796836639, T1 1796836836; W1 lines 15, 75) | dom0, sys-firewall, sys-net, sys-usb, sys-whonix (W1 lines 19-23) / the same five (lines 68-72) | 0 of 1162 (`lab2/win-W1/`) | **clean** |

- **Host side of W1:** the sampler shows these processes only:
  - this node's 3 tagged processes (pids 2039612 `timeout`, 2039615 `flock`, 2039618 `python3 dom0-exec.py`), present from 17:17:18.609 to 17:20:35.420;
  - the lab VM's qemu (pid 4125789);
  - two qemu VMs of another run, pid 1150793 `virtgpu-xenlab` and pid 1580665 `virtgpu-attachlab`, both running since Dec 3. They matched the sampler's `hvc1.sock` pattern because their own sockets are under `/srv/qubes-lab/runs/virtgpu.9xi0drYu/{xenlab,attachlab}/run/`. They are separate VMs, not the Qubes lab VM or its transport.
- **`who` in dom0:** only `root hvc1 2026-12-09 12:46`, before and after (W1 lines 17, 74).
- **dom0 journal for T0..T1** (P1 lines 54-85; files in `lab2/dom0-out/`):
  - qubesd: 1542 lines, 0 `Traceback`. Its `vm.*` loggers name only `disp4664` (9 lines), `disp8276` (9), `perf2b2-am-ctl-patched` (5) and `perf2b2-am-ctl-stock` (5) (P1 lines 56-59). App-menu lines name only these four qubes (lines 61-67).
  - sudo: 14 calls, all `PWD=/home/user/appmenus-live` (P1 lines 69-77). They are the script's `cp -p` (2), `install` (1), `systemctl restart qubesd` (2) and `journalctl` (9).
  - sshd, su and login: 0 lines (P1 line 78).
  - runuser: 29 lines (P1 line 80).
    - This node's `runuser -l` session (pid 1124029) opened at 17:17:20 and closed at 17:20:35 (`sessions-window.txt` lines 1 and 71).
    - The other 27 lines are non-login `runuser` sessions opened by uid 0 between 17:17:22 and 17:20:31 (lines 5-19 and 38-49).
  - qrexec policy: 4 lines (P1 lines 82-85).
    - `qubes.GetDate+nanoseconds` came from `disp8276` (17:18:28) and `disp4664` (17:20:02).
    - `qubes.Notifications` came from `sys-net` (17:18:35, 17:20:04); sys-net ran before, during and after the window.
- **qubesd restarts:** the script restarted qubesd twice, as the request says. At the restarts, systemd logged 484 "left-over process" lines for the qubesd unit.

## Restore receipts

P1 = `lab2/raw/172109-P1.txt` (read-back), P2 = `lab2/raw/172136-P2.txt` (collect), P3 = `lab2/raw/172149-P3.txt` (restore), P4 = `lab2/raw/172201-P4.txt` (final read-back), P5 = `lab2/raw/172234-P5.txt` (leftover scan). The baseline right before the window is `lab2/raw/171700-baseline.txt`.

| item | before | after | raw |
|---|---|---|---|
| extension `/usr/lib/python3.13/site-packages/qubesappmenusext/__init__.py` | sha256 `43514622...`, inode 1088907, 1 link, `root:root` 0644, 10991 bytes, mtime 1760054400 (precheck lines 66, 69; baseline line 22) | the same five values: sha256 `43514622494ae967230165cf2bc256ecfbfcc3612ebac8b7bcf506b88bbfbbf5` (P4 line 27), stat (P4 line 30) | precheck, baseline, P4 |
| bytecode `__pycache__/__init__.cpython-313.pyc` and `...opt-1.pyc` | one file with 2 links: inode 1088940, sha256 `c6afebddcd80d9f6896be0eed7a0cf625c47e7c71b9648727fdbe0ff34d35aa6`, mtime 1760054400 (precheck lines 70-71; baseline lines 23-24) | After W1, qubesd had written a new `.pyc` (inode 1103238, sha256 `e8ebb639b9feb8ed7d8e18b5848e5ca1d599d6b7a89c25f703b43644c8c8dfe0`, mtime 1796836834 = 17:20:34), and `rpm -V` showed `..5....T.`, rc 1 (P1 lines 31, 34, 37-38). It was restored with `ln -f ...opt-1.pyc ...pyc` (`ln rc=0`, P3 line 31) and now shows inode 1088940, 2 links, sha256 `c6afebdd...` (P3 lines 33-36; P4 lines 28-29, 31-32). `rpm -V qubes-desktop-linux-common` rc 0 (P3 line 37, P4 line 33). | P1, P3, P4 |
| backup `/root/qubesappmenusext-__init__.py.stock` | absent (precheck) | made by the script (sha256 `43514622...`, P1 lines 39-40), then removed (`backup rm rc=0`, P3 line 50); `No such file or directory` (P4 line 41) | P1, P3, P4 |
| qubes `disp8276`, `disp4664`, `perf2b2-am-ctl-stock`, `perf2b2-am-ctl-patched` | absent (precheck lines 121, 148-151) | `qvm-check: ... non-existent!` for all 4 (P1 lines 48-51). `perf2b2/disp qubes: none` and `perf2b2/disp LVs: none` (P4 lines 20, 26). `qvm-ls` lists 20 qubes, as at precheck (P5 line 29). | P1, P4, P5 |
| their 8 log files in `/var/log/qubes`, `/var/log/xen/console` and `/var/log/libvirt/libxl`, all created inside the window | absent | copied to `lab2/dom0-out/qube-logs/` (P2), then removed (`removed ... (born ...)` 8 times, all born after T0, P3 lines 40-47) | P2, P3 |
| control qubes' menu files `/home/user/.config/menus/applications-merged/user-qubes-vm-directory_perf2b2_dam_dctl_dstock.menu` and `..._dpatched.menu`, still there after `qvm-remove` in both phases (P1 lines 87-88) | absent (the baseline lists no `perf2b2_dam`, baseline lines 31-37) | copied to `lab2/dom0-out/menu-files/` (P2), then removed (born 17:18:43 and 17:20:13, after T0; P3 lines 48-49). `menu files perf2b2-am/disp: none` (P4 line 45). | P2, P3, P4 |
| dom0 work dirs `/home/user/appmenus-live` and `/tmp/perf2b2-appmenus-lab2` | absent (precheck) | removed (`workdirs rm rc=0`, P3 line 51); `No such file or directory` (P4 lines 42-43) | P3, P4 |
| services | all five `active`; qubesd MainPID 297825 since 15:11:24 (precheck lines 74-82) | `qubesd`, `qubes-qmemman`, `qubes-qrexec-policy-daemon`, `xenstored`, `xenconsoled` all `active`. qubesd MainPID 1153296 since 17:20:35, because the script restarted qubesd twice (P4 lines 34-40). | precheck, P4 |
| running qubes | dom0, sys-firewall, sys-net, sys-usb, sys-whonix (baseline; W1 lines 19-23) | the same five at 17:22:03 (P4 lines 21-25) | P4 |

P3 ends with rc 2. That rc comes from its last command, an `ls` of the three removed paths, which prints `No such file or directory` for each (P3 lines 52-54).

**Not restored:**

- Changed by normal operation:
  - `/var/lib/qubes/qubes.xml`, rewritten by qubesd at 17:20:33 (P5 line 16);
  - the mtimes of the directories in P5 lines 13-19;
  - the console logs of the running qubes and `hypervisor.log` (P4 lines 47-50).
- Other nodes' menu files: seven `perf2b2` menu files (`perf2b2_dagentidle`, `perf2b2_dqm_d1` to `d5`, `perf2b2_dtw_dlive_dtest`) were present at baseline (lines 31-37). They were left alone and are still there (P5 lines 22-28).

After the cleanup, the only regular files newer than T0 under `/home/user` (except `.cache`), `/root`, `/var/log/qubes`, `/var/log/xen`, `/var/log/libvirt`, `/tmp` and `/var/tmp` are those four console logs (P4 lines 47-50).

## Other output seen (not part of the verdict)

- At the two qubesd stops, systemd logged:
  - `qubesd.service: Consumed 2h 6min 32.925s CPU time, 2.4G memory peak.` (journal file line 293). That unit had been active since 15:11:24 UTC (precheck).
  - `qubesd.service: Consumed 6min 22.989s CPU time, 2.4G memory peak.` (journal file line 1052). That unit was active 17:18:58-17:20:34.
- `/var/log/xen/console/guest-sys-whonix.log` was 308130286 bytes at 17:22:03 (P4 line 50).

## Lab state left (17:22:36 UTC)

- **Lab VM:** running (qemu pid 4125789), with no `dom0-exec` call in flight (host `pgrep` at 17:22:05). This node did not boot, reset or stop it.
- **dom0:**
  - stock `qubes-desktop-linux-common` files (`rpm -V` rc 0)
  - services active, and the five qubes above running
  - no qube, file or directory from this node left
- **Host:**
  - This node's scripts and outputs are only under `lab2/`. No containers were started.
  - Locally there is only this file. One small probe script, `/tmp/opencode-am2-probe.sh`, was created and removed on the local machine.
