# Live lab run for QubesOS/qubes-core-admin-client#540 (qvm-template: no gzip round trip)

This is the raw record of the run that the PR body cites as "Qubes OS 4.3.2 dom0 (nested test system)". It ran on
2026-12-09 in the nested Qubes OS 4.3.2 lab (KVM on an AWS host, Xen 4.19.6 inside), with dom0 python3-qubesadmin
4.3.36, rpm 4.20.1 and tar 1.35.

- Code tested: `dom0-in/overlay-4.3.patch` on dom0's installed 4.3.36 tools, run from an overlay with `PYTHONPATH`. Its
  `+`/`-` lines are identical to the two tool hunks of the PR head `acd747bd6d81` (checked 2026-12-12). The spec's new
  `Requires:` line was not part of the live run.
- `qvm-template install` of debian-13-minimal 4.3.0-202607181310: the stock tools called `rpm2archive -` twice, the
  patched tools `rpm2archive -n -` twice (`dom0-logs/w1.log`, `w1r.log`, `w2.log`). The root volume sha256 is
  `3bd59fca...` in all three installs.
- The template boots: after the patched install it started and `qvm-run` printed `13.6` (`dom0-logs/w2b.log`). The
  first start (W2) failed with rc 125 because `--skip-start` left the `qrexec` feature unset; W2b set it by hand. W2b
  was not repeated with the stock tools.
- The install times in the record come from a loaded nested lab and are not used as a speed claim.

Below is the lab node's full record, unchanged except that a `lab/X` path in it is `X` in this folder and the AWS host
name is removed.

---

# LAB-RESULTS: lane adminclient (perf2 batch 2), lab node

- Run: 2026-12-09, 13:56-14:37 UTC, shared nested Qubes OS 4.3.2 lab on the AWS host. Marker of this node in every dom0 call: `perf2b2-ac`.
- Raw outputs (AWS): `/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab/`. Relative paths below are under that directory.
- Copies of this file: local `/tmp/ulw-run-b2-TsVfWHiX/lanes/adminclient/LAB-RESULTS.md`, AWS `/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/LAB-RESULTS.md`.

## Requests and results

| PR dir | HANDOFF.md: "Live check request" / Decision | Run | Result |
|---|---|---|---|
| powerstate | `none.` / `Decision: HOLD` | no | not run (task rule: request "none" or Decision HOLD) |
| qvmtemplate | request present / `Decision: READY` | yes | **FAIL** against the request's "PASS (all of)": 3 of 4 criteria met in the patched run W2. Install exit 0, `calls.log` = 2 x `rpm2archive -n -`, and the root digest = `3bd59fca...` all hold. "Starts and prints its Debian version" does not: `qvm-run` gave rc 125 and no version was printed. |

## powerstate

`powerstate/HANDOFF.md`, section `## Live check request`: "none. The saving is a count that follows from the code path [...] no behaviour here needs a running Qubes system." Its decision is `**Decision: HOLD**` / `## Decision: HOLD`. No lab action was taken for this PR.

## qvmtemplate

### Lab reachability and transport

- The lab VM ran throughout: host `the AWS host`, `qemu-system-x86_64 -name qubes-4.3.2-live ... -smp 10 -m 16384`, pid 4125789. That pid is in every pgrep record and in every host-sampler line (`host/*-pgrep.txt`, `host/host-sampler.txt`). Nothing was booted, reset or killed on the host.
- dom0 answered the first probe within 2 s: `raw/135923-503-probe-1.txt` (`DOM0_LIVE_OK`, `2026-12-09T13:59:25Z`, `6.18.64-1.qubes.fc41.x86_64`).
- Every dom0 command went through `/srv/qubes-lab/scripts/dom0-exec-locked.sh` (hvc1 console, flock on `/srv/qubes-lab/vm/hvc1.lock`). Calls went via `d0.sh`, which adds a first line `: perf2b2-ac <name>`, writes one raw file per call to `raw/` and runs under `ulimit -v 8000000`. Both lab scripts were read first and not modified.
- Long steps ran in the dom0 background as `user`: `setsid -f runuser -l user -c "bash /tmp/perf2b2-ac/<step>.sh > <step>.log 2>&1; echo STEPRC=$? > <step>.done"`. They were polled every 20 s with short locked calls (`wait-step.sh`, logs `host/poll-<step>.log`).
- The scripts run in dom0 are in `dom0-in/`. They went in as `dom0-in.tgz` (sha256 `59e3eb04ce3f7991caf8c233436bf54f678b77266213fd9c95e6b000833861f2` on both ends, `raw/140442-045-in-extract.txt`).
- The dom0 step logs came back out as `dom0-logs.tgz` (sha256 `5ed0dfdc0ea9f0b2e57e1a175c8eac1abb136be8039ab26fd24c4550be9ccc4f` on both ends, `raw/143620-053-copyout-logs.txt`) and are unpacked in `dom0-logs/`.

### dom0 package versions involved (`raw/140121-377-baseline.txt`)

````text
Qubes release 4.3.2 (R4.3)
python3-qubesadmin-4.3.36-1.fc41.noarch
qubes-core-admin-client-4.3.36-1.fc41.noarch
rpm-4.20.1-1.fc41.x86_64
tar-1.35-4.fc41.x86_64
qubes-core-dom0-4.3.53-1.fc41.noarch
qubes-core-dom0-linux-4.3.26-1.fc41.x86_64
lvm2-2.03.25-4.fc41.x86_64
xen-hypervisor-4.19.6-7.fc41.x86_64
python3-3.13.9-1.fc41.x86_64
````

- dom0 kernel: `6.18.64-1.qubes.fc41.x86_64` (probe).
- `rpm -V python3-qubesadmin qubes-core-admin-client`: no output, `rpmV_rc=0`, before and after the run.
- Package freshness (check only, nothing installed; `raw/141111-244-fresh-result.txt` = `dom0-logs/fresh.log`, 14:04:57-14:10:35Z):
  - `qubes-dom0-update --check-only` gave `No dom0 updates available`, `check-only rc=0`.
  - `qubes-dom0-update --check-only --enablerepo=qubes-dom0-security-testing` gave `No dom0 updates available`, `check-only security-testing rc=0`.
- Template package used: `qubes-template-debian-13-minimal-0:4.3.0-202607181310.rpm`, fetched with `qvm-template download` (UpdateVM sys-net). It is 218,697,632 bytes with sha256 `9c1e647435eaee4575538403f7b5ce084bf068ef87119ecdc6305e0fbb27624a` (`raw/141356-513-dl-result.txt`).

### Preconditions of the request

| precondition | observed | raw |
|---|---|---|
| python3-qubesadmin 4.3.x | 4.3.36 | `raw/140121-377-baseline.txt` |
| `qvm-check debian-13-minimal` fails | `qvm-check: debian-13-minimal: non-existent!`, `qvm-check_rc=1` | `raw/140121-377-baseline.txt`, `dom0-logs/prep.log` |
| UpdateVM can download templates | `download exit 0` | `raw/141356-513-dl-result.txt` |
| about 21 GiB free in the default pool | `default_pool=vm-pool`, driver `lvm_thin`, size `91591016448`, usage `22797003993` | `raw/140121-377-baseline.txt` |

### Deviations from the request's command list

1. **Qube name.**
   - Both installs ran `qvm-template install --name perf2b2-ac-d13min --skip-start "$RPM"`. Every later command that names the qube used `perf2b2-ac-d13min` instead of `debian-13-minimal`, because the lab rule says throwaway qubes are named `perf2b2-*`.
   - `--name` is an option of the installed 4.3.36 tool (`qvm_template.py:178`, `raw/140210-218-src-name-remove.txt`).
   - The download command and the RPM glob are unchanged.
2. **`patch` is not installed in dom0.**
   - The request's line `patch -d /tmp/qvmt-ab -p1 --dry-run < overlay-4.3.patch && patch -d /tmp/qvmt-ab -p1 < overlay-4.3.patch` printed `patch: command not found` and `patch rc=127` (`dom0-logs/prep.log`, call `raw/140458-573-prep.txt`). No package was installed.
   - Instead, the same two commands ran with GNU patch 2.7.6 on the AWS host, on copies of the two tool files whose sha256 equals dom0's installed files (`86c489a7...` qvm_template.py, `74b1e2d5...` qvm_template_postprocess.py; copied from `qvmtemplate/trees/r43-pre/`). The output was `checking file` x2, `patching file` x2, `patch rc=0`, and `grep -c` gave 1 and 1 (`host/host-patch.log`).
   - The two patched files (sha256 `61b78d228756bd810670ffaa320c363997f889e70388a9483f032feffbfb08f5`, `a2ff8b362f8729116160d34ceb63b252655c47afe78040a72895b69cdc8f32db`) were copied over the dom0 overlay copy as `overlay-patched.tgz` (sha256 `809ca2df...` on both ends).
   - In dom0 (`raw/140654-642-ov-install.txt`):
     - the overlay files have the same sha256 values;
     - the request's `grep -c "'rpm2archive', '-n', '-'"` gives `:1` and `:1`;
     - `diff -rq` of the installed package against `/tmp/qvmt-ab/qubesadmin` lists only these 2 files;
     - the installed files are unchanged.
3. **Order.**
   - The stock control ran first (W1) and the patched run second (W2), as the task says ("stock first then patched"). The request lists the patched run first and the control as optional.
   - The stock-installed qube was removed between the two with the request's remove command (`dom0-in/rm1.sh`: `qvm-template --yes remove`).
4. **How the commands ran.**
   - The commands ran as `user` from scripts (`runuser -l user`), in the dom0 background, with polling. The dom0 work dir was `/tmp/perf2b2-ac` (removed at the end).
   - Read-only lines were added: `wc -l` of calls.log, `qvm-volume info ... vid/size`, `ls -l /dev/<vid>`, `blockdev --getsize64`, timestamps, and a final `qvm-ls` in W2.
5. **Repeated control.** W1 was contaminated (see below), so the stock control ran once more as W1r, with an identical script (sha256 `98995b01...`). W1r was contaminated as well, and there was no further repetition.
6. **Extra steps after W2.** W2 failed its last criterion. After it, read-only diagnostics were taken, plus one additional step W2b that is not part of the request (see below).

### Commands as run (dom0, as `user`)

Setup (`dom0-in/prep.sh`, sha256 `01a45a94...`) ran the request's lines in order:

1. `SP=$(python3 -c ...)`
2. `mkdir -p /tmp/qvmt-ab /tmp/qvmt-shim /var/tmp/qvmt-dl`
3. `cp -a "$SP/qubesadmin" /tmp/qvmt-ab/`
4. the patch line (failed, see deviation 2)
5. `grep -c ...`
6. the shim `printf ...` and `chmod +x`

The shim created (`dom0-logs/prep.log`):

````text
#!/bin/sh
echo "rpm2archive $*" >> /tmp/qvmt-shim/calls.log
exec /usr/bin/rpm2archive "$@"
````

Download (`dom0-in/dl.sh`): `qvm-template download --downloaddir /var/tmp/qvmt-dl debian-13-minimal`, then `sha256sum /var/tmp/qvmt-dl/*.rpm`.

W1 and W1r, the stock control (`dom0-in/w1.sh`, sha256 `98995b01ad4abb0475899a012fe8ee039e6745e6c2ddd6461f5c28f4218a6c59`):

````sh
N=perf2b2-ac-d13min
RPM=$(ls /var/tmp/qvmt-dl/qubes-template-debian-13-minimal-*.rpm)
: > /tmp/qvmt-shim/calls.log
time env PATH=/tmp/qvmt-shim:$PATH qvm-template install --name $N --skip-start "$RPM"; echo "install exit $?"
cat /tmp/qvmt-shim/calls.log
qvm-volume info $N:root pool
V=$(qvm-volume info $N:root vid)
sudo head -c 21474836480 /dev/$V | sha256sum
````

W2, the patched run (`dom0-in/w2.sh`, sha256 `b2a2c8dbff10b17637ea19d31af4f9c3c9cb9f0341f7669cfd5fd2d4627f8694`): the same lines with `time env PYTHONPATH=/tmp/qvmt-ab PATH=/tmp/qvmt-shim:$PATH qvm-template install ...`, followed by:

````sh
qvm-start $N && qvm-run -p $N 'cat /etc/debian_version'; echo "start+run rc=$?"; qvm-shutdown --wait $N; echo "shutdown rc=$?"
````

### Results against the request's PASS criteria

| criterion ("PASS (all of)") | W1 stock (contaminated) | W1r stock (contaminated) | W2 patched (clean window) | W2 verdict |
|---|---|---|---|---|
| install exit 0 | `install exit 0` | `install exit 0` | `install exit 0` | PASS |
| `calls.log` has exactly 2 lines, both `rpm2archive -n -` | 2 lines: `rpm2archive -`, `rpm2archive -` | 2 lines: `rpm2archive -`, `rpm2archive -` | 2 lines: `rpm2archive -n -`, `rpm2archive -n -` | PASS |
| root-volume digest = `3bd59fca54f29a282340e5e8e24642291f14822aada2c8ac500c29f17a03c4b4` | `3bd59fca54f29a282340e5e8e24642291f14822aada2c8ac500c29f17a03c4b4` | `3bd59fca54f29a282340e5e8e24642291f14822aada2c8ac500c29f17a03c4b4` | `3bd59fca54f29a282340e5e8e24642291f14822aada2c8ac500c29f17a03c4b4` | PASS |
| the template then starts and prints its Debian version | not part of the control | not part of the control | No version printed. Output: `qrexec-client[159650]: qrexec-daemon-common.c:268:connect_unix_socket: connect /var/run/qubes/qrexec.perf2b2-ac-d13min: No such file or directory`, then `start+run rc=125`, `qvm-shutdown: error: Failed to shut down: perf2b2-ac-d13min`, `shutdown rc=1`. The final `qvm-ls` shows `perf2b2-ac-d13min Running`. | **FAIL** |
| **overall** | | | | **FAIL** (3 of 4) |

- Root volume in all three installs: `pool=vm-pool vid=qubes_dom0/vm-perf2b2-ac-d13min-root size=21474836480`. `blockdev --getsize64` gave `21474836480`.
- Raw outputs:
  - W1: `raw/141737-219-w1-result.txt` (= `dom0-logs/w1.log`)
  - W1r: `raw/143501-935-w1r-result.txt` (= `dom0-logs/w1r.log`)
  - W2: `raw/142852-466-w2-result.txt` (= `dom0-logs/w2.log`)
- RPM digest: the request expected RPM sha256 `9a43582a...`, but the downloaded RPM has `9c1e6474...` (218,697,632 bytes). The AWS copy `qvmtemplate/livecheck/qubes-template-debian-13-minimal-4.3.0-202607181310.noarch.rpm` is 218,701,232 bytes. Following the request ("else use the stock control below for the digest"), the stock control's root digest is `3bd59fca...`, the same as W2's.
- Install times printed by `time`, from the nested lab. They are informational only, not a speed-up, and not comparable across windows:

  | window | real | user | sys |
  |---|---|---|---|
  | W1 | 1m44.848s | 1m22.349s | 1m35.406s |
  | W1r | 1m38.017s | 1m19.315s | 1m33.376s |
  | W2 | 1m21.085s | 0m36.184s | 1m34.464s |

### Read-only diagnostics after W2 (`raw/143012-765-w2-diag.txt`)

- `qvm-features perf2b2-ac-d13min` lists only `default-menu-items`, `menu-items`, `netvm-menu-items` and the `template-*` entries. It has no `qrexec` entry.
- The qubesd journal lines for the qube after the start are `14:27:20 Starting qube perf2b2-ac-d13min`, `14:27:22 Setting Qubes DB info for the qube`, `Starting Qubes DB` and `Activating qube`. There is no later line for it up to the diagnostics call at 14:30:12Z.
- Guest console log (`dom0-logs/qube-logs/guest-perf2b2-ac-d13min.log`, lines 751-753): `[2026-12-09 14:27:51] Debian GNU/Linux 13 perf2b2-ac-d13min hvc0` and `perf2b2-ac-d13min login:`.

### Additional step W2b (not part of the request)

Script `dom0-in/w2b.sh` (sha256 `a20f14aaf9a876859c4a637d30d8f4011344ebe6083efe16aa7e5583e9aec299`); output `raw/143206-969-w2b-result.txt` (= `dom0-logs/w2b.log`). It ran on the same qube, installed by the patched tool in W2:

1. `qvm-shutdown --wait --timeout 300` gave `shutdown rc=0`, and the qube was `Halted`.
2. `qvm-features perf2b2-ac-d13min qrexec 1` gave `features rc=0`.
3. The request's line `qvm-start $N && qvm-run -p $N 'cat /etc/debian_version'; ...; qvm-shutdown --wait $N` printed `13.6`, then `start+run rc=0` and `shutdown rc=0`, and the qube was `Halted`.

W2b does not change the W2 verdict above.

### Contamination checks

- Before and after each window, two records were taken:
  - host `pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes"` (`host/<window>-before-pgrep.txt`, `host/<window>-after-pgrep.txt`);
  - dom0 `qvm-ls --running` (`raw/*-<window>-before-qvmls.txt`, `raw/*-<window>-after-qvmls.txt`).
- During the whole session, `host-sampler.sh` logged every dom0-exec process every 0.5 s (`host/host-sampler.txt`). `win-check.sh` lists the processes without this node's marker (`host/win-<window>.txt`).
- In every pgrep record, the only matching process outside this node's own calls was the lab VM (qemu pid 4125789).
- "Same 5" below means dom0, sys-firewall, sys-net, sys-usb and sys-whonix.

| window | host UTC | `qvm-ls --running` before / after | foreign dom0 calls in the window (sampler) | status |
|---|---|---|---|---|
| download (preparation) | 14:11:13.629-14:14:01.420 | same 5 / same 5 | 14:11:35.376-14:11:38.085: `dom0-exec.py qvm-ls --raw-data --fields NAME,CLASS,TEMPLATE,STATE \| grep -E "Running\|Te...` | foreign call recorded; not a measurement window |
| W1 stock | 14:14:58.400-14:17:37.209 | same 5 / same 5 | 14:16:32.627-14:16:35.356: `dom0-exec.py qvm-ls --raw-data --fields NAME,CLASS,TEMPLATE,STATE default-dvm sys-firewall sys-usb sys-net sys-whonix` | **contaminated** |
| W2 patched | 14:25:34.003-14:28:52.456 | same 5 / same 5 + `perf2b2-ac-d13min Running TemplateVM` | none (`FOREIGN_COUNT 0`) | clean |
| W2b (extra) | 14:30:38.005-14:32:06.960 | same 5 + `perf2b2-ac-d13min Running` / same 5 | none (`FOREIGN_COUNT 0`) | clean |
| W1r stock | 14:32:27.907-14:35:01.913 | same 5 / same 5 | 14:33:38.335-14:33:41.030: `dom0-exec.py systemctl is-active qubes-qmemman qubesd; P=$(systemctl show -p MainPID --value qubes-qmemman); tr ... < /proc/$P/cmdline; ...; tr ... < /proc/$P/environ` | **contaminated** |

- Whole session (13:59:23.504-14:36:50.490Z, `host/win-session.txt`): 3 foreign calls (6 process lines: flock plus python3 each). They are the three listed above. The lab VM pid set was `qemu=[4125789 ]` throughout.
- W1 and W1r are marked contaminated as the lab rule requires. Each was detected after its window had ended, and neither was continued. Their outputs are listed above with that mark.

### Restore receipts

| item | receipt | raw |
|---|---|---|
| request's restore (`dom0-in/restore.sh`) | `remove exit 0`, `qvm-check: perf2b2-ac-d13min: non-existent!`, `rm rc=0`. `/tmp/qvmt-ab`, `/tmp/qvmt-shim` and `/var/tmp/qvmt-dl`: `No such file or directory` | `raw/143519-663-restore-1.txt` |
| throwaway qube removed after each install | rm1 and rm2: `remove exit 0`, `non-existent!` | `raw/141813-186-rm1.txt`, `raw/143219-791-rm2.txt` |
| final qube read-back | `perf2b2 qubes: 0  perf2b2 LVs: 0`, `qvm-check: debian-13-minimal: non-existent!` | `raw/143643-034-restore-4-final.txt` |
| installed files, sha256 at baseline and at the end | `qvm_template.py` `86c489a75832f5165cf0a92f4dac693a05f5c31d5430b6828ed9290d333a19fb`; `qvm_template_postprocess.py` `74b1e2d5eb89768e8a5926ac9a88da28bf34adcb8d3abff311770da8c39981f8`; `/usr/bin/qvm-template` `e6f1eea6...`; `/usr/bin/qvm-template-postprocess` `c8123ae0...`; `/usr/bin/rpm2archive` `4e0c4cf1...`. All identical before and after. `rpm -V python3-qubesadmin qubes-core-admin-client` rc 0 before and after | `raw/140121-377-baseline.txt`, `raw/143643-034-restore-4-final.txt` |
| services | `systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon`: `active`, `active`, `active` | `raw/143643-034-restore-4-final.txt` |
| files the run created outside the request's paths | `/home/user/.cache/qvm-template` (empty dir, absent at baseline); `/var/log/qubes/qrexec.perf2b2-ac-d13min.log`; `/var/log/qubes/qubesdb.perf2b2-ac-d13min.log`; `/var/log/xen/console/guest-perf2b2-ac-d13min.log`; `/home/user/.config/menus/applications-merged/user-qubes-vm-directory_perf2b2_dac_dd13min.menu`; dom0 work dir `/tmp/perf2b2-ac`. The logs and the menu file were copied first to `dom0-logs/qube-logs/` (sha256 equal to dom0's: `raw/143605-866-stage-qube-logs.txt`, `raw/143617-704-stage-menu.txt`), then removed: `rm logs+menu rc=0`, `rmdir cache rc=0`, `rm workdir rc=0`. Final: every listed path `No such file or directory`, `my qube files left: 0` | `raw/143640-680-restore-3-cleanup.txt`, `raw/143643-034-restore-4-final.txt` |
| `/var/tmp` | same entries as at baseline; `/var/tmp/qvm-template.lck` does not exist | `raw/143527-670-restore-2-readback.txt` |
| running qubes at the end | dom0, sys-firewall, sys-net, sys-usb, sys-whonix (the same set as at the first probe) | `raw/143643-034-restore-4-final.txt`, `raw/143645-968-final-qvmls.txt` |
| host | sampler stopped (`SAMPLER-STOP` 2026-12-09T14:36:48.960Z); no process of this node left (`pgrep -af "adminclient/lab"`: none) | `host/host-sampler.txt` |

The run installed or updated no dom0 package. It changed no lab script, disk image, repository configuration or other session's qube. security-testing was enabled for one `--check-only` command only.

### Files on AWS (under `lab/`)

- `d0.sh`, `host-sampler.sh`, `win-check.sh`, `win-mark.sh`, `wait-step.sh`, `w2-start.sh`, `copyout.sh`: host helpers of this node.
- `dom0-in/`: scripts and patch copied into dom0, plus `dom0-in.tgz` and `dom0-in.tgz.sha256`.
- `overlay-host/`, `overlay-patched.tgz` and `host/host-patch.log`: the host-side application of `overlay-4.3.patch` (sha256 `d3642647585f0322c5bc90c3f812879f392614174d987cc32e6b72e654d4aeaa`).
- `raw/`: one file per dom0 call (58 files).
- `host/`: pgrep records, sampler log, window checks, poll logs.
- `dom0-logs/`: dom0 step logs and the removed qube's logs, copied out.
