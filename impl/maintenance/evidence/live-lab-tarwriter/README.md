# Live lab run for QubesOS/qubes-core-admin#1007 (tarwriter: check a whole zero buffer at once)

This is the raw record of the run that the PR body cites as "On a Qubes OS 4.3.2 test system (LVM thin)". It ran on
2026-12-09 in the nested Qubes OS 4.3.2 lab (KVM on an AWS host, Xen 4.19.6 inside), with qubes-core-dom0 4.3.53 and
qubes-core-admin-client 4.3.36.

- Code tested: `dom0-in/tarwriter-fastzero.diff`, applied to the installed `qubes/tarwriter.py`. Its `+`/`-` lines are
  identical to the `qubes/tarwriter.py` hunk of the PR head `5ba01b24ab92` (checked 2026-12-12).
- Same output: the stock and the patched module wrote the same tar stream from a real qube's private volume (2 GiB LV,
  200 MiB of data): sha256 `613fcea0...` and 210125312 bytes both times (`dom0-worklogs/logs/s3-check1.log`,
  `s3x-streamsize.log`).
- With the patched module installed: `qvm-backup` rc 0 and `qvm-backup-restore --verify-only` rc 0
  (`dom0-worklogs/logs/s5-check2.log`). The request's verify glob (`qubes-backup-*`) matched no file with the stock
  module either; see "PASS/FAIL" below.
- Functional check only: no timing comes from this run, so the lab host's KSM setting does not affect it.

Below is the lab node's full record, unchanged except that a `lab/X` path in it is `X` in this folder
(`raw/` = one file per dom0 call, `dom0-worklogs/` = byte-exact logs copied out of dom0, `host/` = host-side samplers).

---

# coreadmin lane: LAB-RESULTS (perf2 batch 2, 2026-12-09)

Written by the coreadmin lab node. Every dom0 command went through `/srv/qubes-lab/scripts/dom0-exec-locked.sh`
(hvc1 console, flock on `/srv/qubes-lab/vm/hvc1.lock`), called by the logging wrapper `lab/d0.sh`. Each call is kept in
`lab/raw/<HHMMSS-ms>-<name>.txt` with the command, its output, rc and host UTC times.
Paths are relative to `/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/coreadmin/` on AWS unless they start with `/`.

## Summary

| PR | requested check | result |
|---|---|---|
| r43powerstate | none ("Live check request: none") | nothing run |
| tarwriter | check 1: stock and patched tarwriter write the same tar stream from a real qube volume | **PASS** |
| tarwriter | check 2, commands as written: `qvm-backup` + `qvm-backup-restore --verify-only` with the patched tarwriter installed | **FAIL**: `verify rc=1`. The request's glob `~/tw-live/backup/qubes-backup-*` matched no file. This qvm-backup named the file `qubes-2026-12-09T134430`, so qvm-backup-restore got the literal pattern and raised `FileNotFoundError`. |
| tarwriter | check 2 with the same verify command pointed at the file qvm-backup created (one extra line, labelled) | **PASS**: `backup rc=0`, `verify rc=0`, installed file sha256 = patched file sha256 |

- Stock control (not requested): the same check-2 commands with the installed stock tarwriter gave the same split.
  `backup rc=0`; the request's glob gave `verify rc=1` (`FileNotFoundError`); the created file gave `verify rc=0`.
- Contamination: none detected in any window (section "Contamination checks").
- Restore: the installed module and its bytecode files are back to exactly their earlier state (sha256, size, mode,
  owner, mtime, inode, link count). `rpm -V` shows no tarwriter line. The throwaway qube, its volumes and the dom0 work
  dir are removed. Receipts are in "Restore receipts".

## Lab, transport and versions

- Lab VM: qemu pid 4125789 (`-name qubes-4.3.2-live -m 16384 -smp 10`), the same pid in every host sample of the run
  (`lab/host/whole-run-sampler.txt`). This node did not boot, reset or modify it.
- dom0 answered the first probe in 3 s: `DOM0_LIVE_OK`, kernel `6.18.64-1.qubes.fc41.x86_64`; the console shell is root
  (`raw/133046-221-probe-1.txt`).
- Both transport scripts were read first and not modified. `dom0-exec-locked.sh` runs `dom0-exec.py` under the flock.
  `dom0-exec.py` runs each command in a subshell of the shared root console on hvc1.
- dom0 versions (`raw/133110-256-baseline-versions.txt`; the request's own `rpm -q` line is in
  `dom0-worklogs/logs/s1-prep.log`):
  - Qubes release 4.3.2 (R4.3)
  - `qubes-core-dom0-4.3.53-1.fc41.noarch`, which owns `/usr/lib/python3.13/site-packages/qubes/tarwriter.py`
  - `qubes-core-admin-client-4.3.36-1.fc41.noarch` (qvm-backup, qvm-backup-restore)
  - `qubes-core-dom0-linux-4.3.26-1.fc41`, `qubes-utils-4.3.19-1.fc41`
  - `python3-3.13.9-1.fc41`, `lvm2-2.03.25-4.fc41`, `util-linux-2.40.4-1.fc41`, `sudo-1.9.17-2.p1.fc41`
  - `xen-4.19.6-7.fc41`, `xen-hypervisor-4.19.6-7.fc41`
  - `patch`: "package patch is not installed". BusyBox v1.36.1 (`/usr/sbin/busybox`) has a `patch` applet
    (`raw/133150-404-baseline-env.txt`, `raw/133212-076-baseline-tools.txt`).
- Package freshness: not re-checked by this node. At 12:50 UTC the lab node recorded "No dom0 updates available" from
  `qubes-dom0-update --check-only`, both with and without `--enablerepo=qubes-dom0-security-testing`
  (`lanes/qmemman/lab/raw/125058-fresh2-result.txt`, summarized in `lanes/lab/LAB-STATE.md`). The versions above are
  the ones LAB-STATE.md lists after that update.
- Storage: `default_pool` is `vm-pool`, driver `lvm_thin`, volume group `qubes_dom0` (`raw/133150-404-baseline-env.txt`).
  The request's "not applicable" case for file-reflink pools does not apply here.
- dom0 user: `user` (uid 1000, groups wheel and qubes). `sudo -n true` as `user` returned rc 0.

## r43powerstate

The HANDOFF section `## Live check request` says "none". Nothing was run for this PR.

## tarwriter

### How the request was run

- The request's script was split into step scripts. Each ran in dom0 as the normal user `user`, detached from the
  console, under `bash -x`: `setsid -f setpriv --reuid=user --regid=user --init-groups env -i HOME=/home/user ... bash -x ./<step>.sh > logs/<step>.log 2>&1`.
  In every log, each command appears on a line starting with `+ `, followed by its output.
- The step scripts are on AWS in `lab/dom0-in/`, with sha256 sums in `lab/dom0-in.sha256`. They were copied into
  `~/tw-live/` in dom0 as base64 over hvc1, with sha256 checked on both ends (`raw/133738-094-push-9-extract.txt`,
  `raw/134141-342-push-s3x.txt`, `raw/134325-753-push-s4x-control-verify.sh.txt`, `raw/134328-118-push-s5-check2.sh.txt`).
- The dom0 work logs were copied out before the work dir was removed: `lab/dom0-worklogs/`, from the tarball
  `lab/dom0-worklogs.tgz`. Its sha256 `9abdc2bb842f9abcbf746d9d280aa2e2febc411ac3ad06a1485ebd25be15cbc9` was the same in
  dom0 and on AWS (`raw/134738-736-copyout-worklogs.txt`). The `raw/*-log.txt` files for s4 and s5 are display copies
  with progress lines folded; the byte-exact logs are in `lab/dom0-worklogs/logs/`.

Deviations from the request text. Every other line ran verbatim.

1. Qube name: `tw-live-test` became `perf2b2-tw-live-test` everywhere, including the LV name (lab rule: throwaway
   qubes are named `perf2b2-*`).
2. `patch`: GNU patch is not installed in this dom0. The request's line `cp "$T" tarwriter.py.stock && cp "$T" tarwriter.py && patch tarwriter.py < tarwriter-fastzero.diff`
   ran unchanged, with `patch` defined as a shell function that calls `busybox patch`.
   Cross-check: GNU patch 2.7.6 on the AWS host was run on a byte-identical copy of the installed file, fetched over
   hvc1 with sha256 `d47c52aa...` on both ends. It printed `Hunk #1 succeeded at 92 (offset -1 lines).` and
   `Hunk #2 succeeded at 101 (offset -1 lines).` Its result has the same sha256 as the busybox result in dom0:
   `158a1f9e32ef7081a2a194ed4d0b47f2358a03e5cb6b6d79d618dc8caa4d0f43`
   (`lab/host/gnu-patch-crosscheck/sha256.txt`, `raw/133702-127-fetch-installed-tarwriter.txt`).
3. Added on the throwaway qube only: `qvm-prefs perf2b2-tw-live-test qrexec_timeout 600`.
4. Added and marked "extra" in the scripts: hash and stat read-backs, `pipestatus` lines in check 1, a listing of the
   written file, and the exact-restore lines (module mtime and bytecode hard link; see "Restore receipts").
5. Added, not requested: s3x (stream sizes and a `tar -tvv` listing of the check-1 stream) and s4/s4x (stock control
   for check 2).
6. Check 2's verify: the request's verify line failed in the stock control (s4) because its glob matched no file.
   s5 therefore got one extra line, `qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup/qubes-*`,
   placed directly after the request's own verify line, which was kept and ran first. The earlier version of s5
   (sha256 `a097b0a3...`, without that line) was copied to dom0 but never run. It is kept as
   `lab/dom0-in/s5-check2.sh.v1-pushed-not-run`. The version that ran has sha256 `ed609143...`.
7. The request's last restore line, `cd ~ && rm -rf ~/tw-live`, ran after the logs were copied out
   (`raw/134756-051-s7-rm-workdir.txt`).
8. My annotation line in s5 contained an unquoted `;`, so bash ran the words after it as a command:
   `./s5-check2.sh: line 13: the: command not found`. It had no other effect; the following lines ran
   (`dom0-worklogs/logs/s5-check2.log`).

### Steps and raw outputs

**s1, prep (window W1).** Log: `dom0-worklogs/logs/s1-prep.log`, `raw/133907-843-s1-prep-log.txt`.
- `sha256sum tarwriter-fastzero.diff`: `9eaea1791c8943d53f503707b8c8d7a2f0820030c8519b022152f593e165f583`, the requested hash.
- `rpm -q qubes-core-dom0 qubes-core-admin-client`: `qubes-core-dom0-4.3.53-1.fc41.noarch`, `qubes-core-admin-client-4.3.36-1.fc41.noarch`.
- `T=/usr/lib/python3.13/site-packages/qubes/tarwriter.py`; `installed.sha`: `d47c52aad5dfdbaab8af66a34d95689f7d9f3d94248464e79e6313b05e59fd62`.
- `patching file tarwriter.py`, then `patch rc=0`.
- `grep -c zero_buf tarwriter.py.stock tarwriter.py`: `tarwriter.py.stock:0` and `tarwriter.py:2`. The request's
  comment said "expect 0 and 3". The diff adds two lines that contain `zero_buf`: `zero_buf = bytes(BUF_SIZE)` and
  `if buf_len == BUF_SIZE and buf == zero_buf:` (`lab/host/gnu-patch-crosscheck/gnu-patched.diff`).
- Work copies: `tarwriter.py.stock` has `d47c52aa...` (the installed hash); `tarwriter.py` has `158a1f9e...`.

**s2, throwaway qube (W1).** Log: `dom0-worklogs/logs/s2-qube.log`, `raw/134027-747-s2-qube-log.txt`.
- `qvm-create --class AppVM --label red perf2b2-tw-live-test` printed nothing; then `write rc=0`.
- In the qube: `/home/user/rand` is 209715200 bytes; `/rw` shows 201M used of 2.0G.
- After `qvm-shutdown --wait`: pool `vm-pool`, `driver=lvm_thin`, `V=/dev/qubes_dom0/vm-perf2b2-tw-live-test-private`.
  The LV is 2.00g with Data% 14.57, and `qvm-ls` shows the qube as `Halted`.

**s3, check 1 (W2).** Log: `dom0-worklogs/logs/s3-check1.log`, `raw/134108-024-s3-check1-log.txt`.
- Stock: `613fcea0d717b85a8cef298444d0246f528ec25b879ecd0c414e07a69fc5d0cb  -`, `pipestatus=0 0 0`.
- Patched: `613fcea0d717b85a8cef298444d0246f528ec25b879ecd0c414e07a69fc5d0cb  -`, `pipestatus=0 0 0`.
- `CHECK1_PASS`.

**s3x, extra (W2).** Log: `dom0-worklogs/logs/s3x-streamsize.log`, `raw/134151-290-s3x-streamsize-log.txt`.
- The same two commands piped to `wc -c`: stock `210125312`, patched `210125312` bytes.
- The patched stream piped to `tar -tvvf -`: `-rw-r--r-- 0/0      2147483648 1970-01-01 00:00 private.img`.

**s4, stock control backup (W3, not requested).** Log: `dom0-worklogs/logs/s4-control.log`, `raw/134242-432-s4-control-log.txt`.
- `sha256sum -c installed.sha` printed OK before and after (stock module installed).
- `qvm-backup`: perf2b2-tw-live-test, 298.4 MiB; `backup rc=0`. File: `backup-stock/qubes-2026-12-09T134213`
  (209827840 bytes, root:root 644).
- The request's verify line, on `backup-stock/qubes-backup-*`, printed
  `FileNotFoundError: [Errno 2] No such file or directory: '/home/user/tw-live/backup-stock/qubes-backup-*'`; `verify rc=1`.

**s4x, stock control verify (W3b, not requested).** Log: `dom0-worklogs/logs/s4x-control-verify.log`, `raw/134404-022-s4x-control-verify-log.txt`.
- `qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup-stock/qubes-*` expanded to
  `.../qubes-2026-12-09T134213`. It printed `-> Verifying perf2b2-tw-live-test...`,
  `Extracting data: 298.4 MiB to restore` and `-> Done.`; `verify rc=0`.

**s5, check 2 (W4).** Log: `dom0-worklogs/logs/s5-check2.log`, `raw/134551-527-s5-check2-log.txt`.
- `sudo cp ~/tw-live/tarwriter.py "$T" && sha256sum "$T" ~/tw-live/tarwriter.py`: both `158a1f9e32ef7081a2a194ed4d0b47f2358a03e5cb6b6d79d618dc8caa4d0f43`.
- `qvm-backup`: 298.4 MiB; `backup rc=0`. File: `backup/qubes-2026-12-09T134430` (209827840 bytes).
- The request's verify line, on `backup/qubes-backup-*`: `FileNotFoundError` on the literal pattern; `verify rc=1`.
- Extra verify on `backup/qubes-*`, which expanded to `qubes-2026-12-09T134430`: `-> Verifying perf2b2-tw-live-test...`,
  `-> Done.`; `verify rc=0`.
- At the end of s5 the installed file was still `158a1f9e...`.
- `__pycache__/tarwriter.cpython-313.pyc` had changed: inode 970244, size 9178, links 1, mtime 1796823876
  (2026-12-09T13:44:36Z, during the backup). `tarwriter.cpython-313.opt-1.pyc` was unchanged (inode 972556,
  sha256 `1309d7f0...`).

### PASS/FAIL against the requested observable

The request's PASS criterion: "the line `CHECK1_PASS` with a hash that is not `e3b0c442...` (empty stream),
`backup rc=0` and `verify rc=0`, while the installed file's hash equals the patched file's. FAIL: anything else."

| observable | observed | result |
|---|---|---|
| `CHECK1_PASS`, hash not the empty-stream hash | `CHECK1_PASS`, `613fcea0...` | PASS |
| installed file's hash equals the patched file's | `158a1f9e...` = `158a1f9e...` | PASS |
| `backup rc=0` | `backup rc=0` | PASS |
| `verify rc=0`, request's command (`qubes-backup-*`) | `verify rc=1`, `FileNotFoundError` on the literal `qubes-backup-*` | FAIL |
| `verify rc=0`, same command on the created file `qubes-2026-12-09T134430` | `verify rc=0` | PASS |

- With the commands exactly as written, check 2 is a FAIL, because of the verify line's glob.
- With the verify pointed at the file qvm-backup created, every requested observable holds.
- The stock control (s4, s4x) splits the same way: rc 1 with the request's glob, rc 0 on the created file.

### Contamination checks

Method:

- Before and after each window, this node recorded `qvm-ls --running` in dom0 (`raw/*-W*-pre-qvmls.txt`,
  `raw/*-W*-post-qvmls-journal.txt`) and the host's `pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes"`
  (`lab/host/W*-pre.txt`, `lab/host/W*-post.txt`).
- A host sampler (`lab/host-sampler.sh`) wrote a line each time the set of dom0-exec processes or the qemu pid changed:
  every 2 s from 13:30:42, every 0.5 s from 13:38:33 until it was stopped at 13:48:25 (`lab/host/host-sampler.txt`).
- Every dom0-exec call of this node starts with the no-op `: perf2b2-coreadmin-lab;`. `lab/win-check.sh` lists any
  dom0-exec process without this marker as FOREIGN (output in `lab/host/W*-sampler.txt` and `lab/host/whole-run-sampler.txt`).
- The dom0 journal of each window is in `dom0-worklogs/logs/W*-journal.txt`.

| window | UTC | qubes running before and after | foreign dom0-exec | qemu pid | dom0 journal in the window |
|---|---|---|---|---|---|
| W1 setup (s1, s2) | 13:38:57-13:40:33 | same set both times: dom0, sys-firewall, sys-net, sys-usb, sys-whonix | 0 (23 samples) | 4125789 | 103 lines: qubesd creating and starting perf2b2-tw-live-test; 4 runuser sessions for `user` with auid 4294967295 (no login session; this node's console commands carry auid 0, ses 2), interleaved with qubesd's "Updating appmenus for 'perf2b2-tw-live-test'" / "Starting Qubes DB" / "Activating qube" lines; this node's 2 sudo commands (`lvchange -ay`, `lvs`); and one line from another qube: `qrexec: qubes.Notifications+: sys-net -> @default: allowed to dom0` (13:39:53) |
| W2 check 1 (s3, s3x) | 13:40:57-13:42:06 | same set | 0 (18) | 4125789 | 67 lines; 5 sudo COMMAND lines, all with this node's `tw-live` paths |
| W3 control backup (s4) | 13:42:07-13:42:48 | same set | 0 (12) | 4125789 | no entries |
| W3b control verify (s4x) | 13:43:40-13:44:09 | same set | 0 (12) | 4125789 | no entries |
| W4 check 2 (s5) | 13:44:24-13:45:58 | same set | 0 (17) | 4125789 | 30 lines; 2 sudo COMMAND lines, both this node's |
| W5 restore (s6) | 13:46:26-13:47:37 | same set | 0 (12) | 4125789 | 82 lines: qubesd removing perf2b2-tw-live-test's appmenus and volumes; 1 runuser session with auid 4294967295, interleaved with those lines; this node's 4 sudo commands |
| whole run, gaps included | 13:38:57-13:48:25 | – | 0 (100) | 4125789 | – |

- Result: no window is marked contaminated. There was no dom0-exec call without this node's marker, no running qube
  other than perf2b2-tw-live-test appeared, there were no sshd logins, and no sudo command came from anyone else.
- The sys-net `qubes.Notifications` line is listed as observed. LAB-STATE.md records that sys-net's
  `qubes.Notifications` calls recur in this lab.
- systemd activated `systemd-hostnamed` at 13:39:21 and 13:46:36, next to qubesd's appmenu updates for
  perf2b2-tw-live-test, and deactivated it 30 s later each time. Its PrivateTmp directory appeared in the `/var/tmp`
  listing of s6 and was gone in the final read-back.
- The local cell that polled s5 was cancelled by the session harness at about 13:45. The dom0 job was not affected:
  s5 wrote its rc file at 13:45:00.819Z, and no dom0-exec process was left on the host at 13:45:35
  (`raw/134536-606-s5-check2-status.txt`).

### Restore receipts

| item | before | after |
|---|---|---|
| `/usr/lib/python3.13/site-packages/qubes/tarwriter.py` | sha256 `d47c52aa...`, size 6924, 644 root:root, mtime 1792195200, inode 972848, links 1 (`raw/133110-256-baseline-versions.txt`, s5 log) | identical: `sha256sum -c installed.sha` printed OK (s6), then `touch -m -d @1792195200` (`dom0-worklogs/logs/s6-restore.log`, `raw/134759-074-final-readback.txt`) |
| `__pycache__/tarwriter.cpython-313.pyc` | sha256 `1309d7f0...`, size 8996, mtime 1792195200, inode 972556, links 2 (a hard link of `.opt-1.pyc`) | identical. After the patched run it was `143cad30...` on inode 970244; s6 re-linked it with `sudo ln -f .../tarwriter.cpython-313.opt-1.pyc .../tarwriter.cpython-313.pyc` |
| `__pycache__/tarwriter.cpython-313.opt-1.pyc` | sha256 `1309d7f0...`, inode 972556 | identical |
| `rpm -V qubes-core-dom0`, lines naming tarwriter | 0 | 0 |
| services | – | `qubesd`, `qubes-qmemman`, `qubes-qrexec-policy-daemon`: active |
| throwaway qube | none (`raw/133150-404-baseline-env.txt`) | `qvm-shutdown --wait` and `qvm-remove --force perf2b2-tw-live-test` (s6). Read-back: perf2b2 qubes 0, perf2b2/tw-live LVs 0, not in `xl list`, no `/var/lib/qubes/appvms/perf2b2-tw-live-test`, 0 appmenu and desktop files, 0 mentions in `qubes.xml` (`raw/134759-074-final-readback.txt`, `raw/135035-359-final-qube-files.txt`) |
| `/etc/qubes/backup/` | empty | empty (directory mtime now 13:44; qvm-backup unlinks its temporary profile) |
| `/var/tmp` | baseline list (`raw/133150-404-baseline-env.txt`) | same list (`raw/134759-074-final-readback.txt`) |
| `/home/user/tw-live` | absent | removed: `ls: cannot access '/home/user/tw-live'` |
| dom0 processes matching `tw-live` or `perf2b2` | – | 0 (`raw/134823-007-final-leftover-procs.txt`) |
| running qubes | dom0, sys-firewall, sys-net, sys-usb, sys-whonix | same |
| host | – | sampler stopped; no dom0-exec process at the end (`lab/host/final-host-state.txt`) |

Not done: no package was installed, qubesd was not restarted, and no other dom0 file was replaced. qvm-create and
qvm-remove changed `qubes.xml` and the appmenus as part of the qube's lifecycle; the read-back above shows the qube is gone.
Host-side scripts (wrapper, sampler, window checker, GNU patch cross-check, copy-out) ran under `ulimit -v 8000000`.
The other host commands were short reads (`ls`, `cat`, `pgrep`). No container, build or benchmark ran.
