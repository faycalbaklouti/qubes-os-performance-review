# Adversarial verification of `notes/qrexec-io.md` (verifier: fable, 2026-12-08)

Scope: every finding of the qrexec-io report, with the five points I was asked to attack.
Method: source reading at the commits in `notes/upstream-commits.txt`, the report's own logs and
scripts, public openQA and GitHub data, two small differential tests against the installed binaries
(real hardware qube `disp4869` and lab dom0), and read-only journal checks on `disp4869`.
I created no qube and changed nothing in the lab. Local test files were deleted afterwards.

## Verdicts

| # | Finding | Verdict | Main correction |
|---|---------|---------|-----------------|
| 1 | File-copy CRC one byte at a time, 4 KiB I/O | CONFIRMED-WITH-CORRECTIONS | CRC equality holds (re-tested on real binaries). The gain proven is CPU time in a same-qube microbenchmark, not copy speed. The zlib variant puts new library code in front of untrusted data in dom0; the in-tree slice-by-8 does not. Diff is incomplete as a patch (no spec change, no test, one unmeasured hunk). Negative-control result is not in the saved log. |
| 2 | `--buffer-size` for qvm-copy / USB proxy | DOWNGRADED to hypothesis | No end-to-end measurement. It leans on two unmerged PRs (#706, #257) as if they were upstream. "up to ~3x" and "~1 GB/s" are projections from a raw-stream test. |
| 3 | PAM + login shell on root / `nogui:` calls | CONFIRMED-WITH-CORRECTIONS | openQA `hw1` is real hardware, but the 10 jobs are Qubes **4.4-devel pull-request** builds. The R4.3 jobs on the same machine show about twice the cost (Fedora 44: 142 to 148 ms per root call, not 76). |
| 4 | tinyproxy 2 KiB relay buffer | CONFIRMED (low impact) | Commit date nit only. |
| 5 | qubes.WaitForSession runs twice | CONFIRMED (source) WITH CORRECTIONS | The lab "qvm-run (gui)" variant never made the dom0-side call (no `DISPLAY` over ssh), so that half is unmeasured. The two waits are not equivalent, and each proposed fix as worded can break something. |

No finding breaks a security invariant of the brief as long as the corrections below are applied.

---

## 1. File copy: CRC-32 and buffer size

### 1a. Is zlib `crc32_z()` bit-identical to `crc32.c`? Yes.

- Table: all 256 entries of `qrexec-lib/crc32.c:53-89` equal the table generated from the reflected
  polynomial 0xEDB88320 (`256 True` from a Python regeneration on the AWS host). Initial value and
  final XOR are 0xFFFFFFFF (`crc32.c:95,99`). That is the zlib/IEEE CRC-32.
- Differential test, **real hardware**, installed binaries (`/usr/lib64/libqubes-rpc-filecopy.so.2`
  from qubes-utils-libs 4.3.19 against `/usr/lib64/libz.so.1`, zlib-ng-compat 2.3.3), calling
  `crc32_z` itself (the report's `crcbench.c` used `crc32()` with a `uInt` cast, not `crc32_z`):
  ```
  equal on 294729 cases; zlib 1.3.1.zlib-ng
  len0 nonNULL: old 12345678 zlib 12345678 | len0 NULL: old 12345678 zlib 0
  init 0x1_00000000, 1 byte: old 7b6530d8 zlib 7a6530d8
  check "123456789": old cbf43926 zlib cbf43926 (expect cbf43926)
  >4GiB chained: 4609552441 bytes, old 2697579d zlib 2697579d, equal after every MiB; cpu 7.2 s
  ```
  Cases: every length 0 to 4200 at every buffer alignment 0 to 64 with random 32-bit start values;
  lengths within 40 bytes of 4096, 8192, 16384, 32768 and 65536 at 32 alignments; every byte value
  from start values 0, all-ones and each single bit. The 4.3 GiB run fed the old code 4096-byte
  reads and zlib 65536-byte reads with an odd final block, as the patch would.
- Same test through `ctypes` in the **lab dom0** (qubes-utils-libs 4.3.19 fc41 against
  zlib-ng-compat **2.2.3** fc41, a different zlib-ng than the qubes have):
  `zlib 1.3.1.zlib-ng cases 36696 mismatches 0 chained equal True`.
- Empty files: `copy_file()` makes no CRC call for size 0 (`copy-file.c:18`); headers are still
  summed. Zero length with a real buffer returns the value unchanged in both.
- More than 4 GiB: there is no length counter in the CRC and each call is at most 65536 bytes
  (`copy-file.c:19-22`) or an `int` (`pack.c:35`, `unpack.c:94`), so no `uInt`/`size_t` limit applies.

Two real differences, both unreachable from the library's own callers:
1. `crc32_z(x, NULL, 0)` returns 0, the old code returns `x`. Callers always pass real buffers
   (`pack.c:139-140,194`, `unpack.c:306,343,372`, `copy-file.c:30`).
2. A start value with bits above bit 31 gives a different result. The sums start at 0
   (`pack.c:242`, `unpack.c:371`) and only ever hold function results, which are 32-bit. The wire
   field `result_header.crc32` is `uint64_t` (`libqubes-rpc-filecopy.h:50`) but is only compared
   (`pack.c:132`), never fed back.
`Crc32_ComputeBuf` is an exported symbol; no other user exists in the cloned repositories under src/.

### 1b. Would a mismatch be caught?

All four programs link the one shared library (`dom0-updates/Makefile`, `file-copy-vm/Makefile`,
core-agent `qubes-rpc/Makefile:16`; lab dom0 `ldd qfile-dom0-unpacker` shows
`libqubes-rpc-filecopy.so.2`). dom0 and each template update separately, and Windows tools have
their own code, so old and new ends will meet for years: identical values are required, and they
are identical.

Only the **sender** compares (`pack.c:132-134`), then exits 1 with "File transfer failed: checksum
mismatch". The receiver has already written the files and exits with its own status. For
`qubes.ReceiveUpdates` the sender is the untrusted UpdateVM, so dom0 never relies on this check.
The report's sentence "the CRC is not a security control" is correct.

Evidence gap: the report says a negative control (receiver CRC off by one bit) gave "checksum
mismatch, exit 1". The script exists (`scripts/interop-neg.sh`, `build/v-badcrc/crc32.c` with
`^ 1`), but `logs/interop-lab.txt` holds only the three passing lines, a zenity "Failed to open
display" warning and `wrapper-ok`. The exit code and message of the negative run are **not in the
saved log**. The source supports the claim; the trace does not exist.

### 1c. Security of adding zlib

- No parsing, validation, size or path handling changes. `unpack.c:223-231` checks sizes before
  `copy_file()`; `copy-file.c:19-23` still reads at most `min(sizeof buf, remaining)`; names and
  links are validated as before. The 64 KiB buffer does not touch any limit. Confirmed.
- **Correction to "the dom0 attack surface does not change".** Today the bytes an UpdateVM sends to
  `qfile-dom0-unpacker` pass through a five-line table loop. With the patch they pass through the
  system zlib-ng CRC code (run-time selected SIMD paths; the sender controls the data, and through
  its write sizes the chunk lengths 1 to 65536 and so the alignment and tail paths). This is a pure
  function with no allocation, and dom0 already ships zlib-ng-compat (121 installed packages need
  `libz.so.1` in the lab dom0), so no new package arrives. But it is new, more complex code touching
  untrusted bytes in dom0 and in the setuid `qfile-unpacker`, and the report should say so instead
  of "nothing changes". An in-tree slice-by-8 (3.0 GB/s in the report's own benchmark, 4.7x the
  current code) has no such cost and no new dependency. Since the 64 KiB vchan caps a copy near
  300 MB/s anyway (see 1e), zlib's extra speed over slice-by-8 buys nothing measurable today.
  **Recommendation: propose slice-by-8 upstream, mention zlib as the alternative.**
- chroot/setuid: the library is a `DT_NEEDED` entry, loaded before `chroot()`
  (`qfile-dom0-unpacker.c:95`). The lab strace counts fit that (+2 `openat`, +3 `mmap` at start,
  nothing else new). I could not strace locally; that zlib-ng opens no file on first use is
  inferred from those counts, not shown directly.
- Timing: the receiver sums attacker-supplied data, the sender its own file; no secret of another
  party is involved either way.

### 1d. Packaging and patch quality

- `filecopy-crc-buffer.diff` applies to main (`git apply --check` clean) and adds `-lz`
  (`readelf`: `NEEDED libz.so.1`). It does **not** add `BuildRequires: pkgconfig(zlib)` to
  `rpm_spec/qubes-utils.spec.in` (only `qubes-kernel-vm-support.spec.in:41` has it, for gptfixer)
  or `zlib` to `archlinux/PKGBUILD.in`. Debian already has `libz-dev` (`debian/control:11`).
  `crc32_z` needs zlib 1.2.9 or newer.
- No test is added. A known-answer check (`"123456789"` gives `0xCBF43926`) plus a comparison with
  the old table in `make check` would make it a tested change. As delivered it is a prototype diff
  with a benchmark, not a "tested fix".
- The `ioall.c` hunk (`copy_fd_all`, 4 KiB to 64 KiB) is unmeasured by the report's own words.
  Drop it to keep the change minimal.
- Open upstream PRs #148 and #150 in qubes-linux-utils also edit `qrexec-lib/unpack.c`; no overlap
  with these lines, but expect a rebase.

### 1e. Numbers and impact

Arithmetic checks out: 524 288 syscalls per GiB per side at 4 KiB; lab strace 32 851 to 2 140
(15x) for the sender and 33 083 to 2 502 (13x, not 15x) for the receiver; CPU saving
(1.96 + 2.22) - (0.20 + 0.38) = 3.6 CPU-s per GiB; all ranges match `logs/fcbench-realhw.txt` and
`logs/fcbench-aws-host.txt`. Issue #5866 really has marmarek's 2026-02-06 pointer to
`copy-file.c#L14` and the 242 MiB/s comment of 2026-11-03; #7546 is closed as its duplicate.

What the numbers are, and are not:
- "1.7 to 2.4 GB/s after the fix" is packer and unpacker in **one qube over a socketpair**, a sparse
  all-zero source, a tmpfs target, Fedora's zlib-ng on a CPU with VPCLMULQDQ (confirmed in
  `/proc/cpuinfo` here). It is not a copy speed. On the AWS host with classic zlib 1.3 (what Debian
  13 templates have) the same test gives 1.4 to 1.8 GB/s and the CRC alone 3.5 GB/s instead of 10.
- The only live end-to-end run (lab, dom0 to qube, patched receiver only) showed **no difference**
  (56 and 64 against 63 and 63 MB/s). The report says so honestly.
- The **patched sender never ran through real qrexec**: the lab run kept dom0's stock sender, and
  `pipe.py` joined the two binaries inside one qube.
- Real hardware today: 242 MiB/s end to end (another user's machine) is already close to the raw
  64 KiB vchan rate measured on this machine (2394 to 2899 Mbit/s, 285 to 346 MiB/s). So the
  transport, not the CRC, most likely bounds wall time now, and Finding 1 alone should be sold as
  "about 3.6 CPU-seconds less per GiB (both ends, Fedora, this CPU)", not as a faster copy.

---

## 2. `--buffer-size=262144` for qvm-copy and the USB proxy: DOWNGRADED

Code facts confirmed: default 64 KiB (`agent/qrexec-agent-data.c:50,364-368`), option at
`agent/qrexec-client-vm.c:102,122`, dom0 fixed at `daemon/qrexec-client.c:45`, no caller passes the
option in any cloned repository, call sites `qubes-rpc/qvm-copy:111`, `qvm-copy-to-vm.gnome:36`,
`qubes.USBAttach:12`. Grant arithmetic is right: 2 x 16 + 1 = 33 pages, 2 x 64 + 1 = 129.
The raw numbers quoted (2394/2899 and 7824/9732 Mbit/s, x3.3) exist in
`/home/user/qubes-perf1/selfvchan/results/realhw-summary.txt`.

Corrections:
1. **#706 and #257 are not upstream.** GitHub API: QubesOS/qubes-core-agent-linux#706 `open,
   merged=False`, QubesOS/qubes-core-qrexec#257 `open, merged=False`, both opened 2026-12-07 by
   faycalbaklouti (as are #258 and qubes-vmm-xen#224). The report writes "done in #706" and
   "#257 retries with 64 KiB if allocation still fails" as if this were shipped behaviour. In main
   and in the installed 4.3.15 a failed allocation ends in `Data vchan connection failed`, exit 1
   (`qrexec-agent-data.c:367-371`), after the user already approved the copy, and the target's
   agent waits up to 120 s (`qrexec-agent-data.c:361`). The proposal must stand without #257.
2. The gate tests the configured limit, not what is free. Where the GUI agent runs the limit is
   2^30 (`cat /sys/module/xen_gntalloc/parameters/limit` here: `1073741824`), so the gate is always
   true there and the real bound is the qube's grant table, which the GUI agent's window buffers
   also use. 96 extra grants per running copy is small, but a failure is a failed copy (point 1).
   In qubes without the GUI agent the limit stays 1024 and the gate keeps 64 KiB: fine.
3. The x2.0 to x2.6 of #706 was, in the PR's own words, "measured with a test program, not with
   this script", on one machine, three disposables per size, 4-vCPU qubes, with a wide spread
   (64 KiB: 1845 to 3540 Mbit/s).
4. **No end-to-end evidence.** "large copies could go up to ~3x faster" (ranked table) and "a copy
   could approach ~1 GB/s" (section 2) are projections from a raw stream with no file-copy
   endpoints. The report labels them unverified, but they are still end-to-end speed-up statements
   in the summary table. Reword to "hypothesis; raw qrexec stream x3.3 on one machine; qvm-copy not
   measured".
5. Security: unchanged for the default policy (calling qube's own pages, target qube maps them).
   Note for completeness that the caller already chooses the ring size for any call the policy
   allows, including calls to dom0; the proposal adds nothing there because `qubes.Filecopy` to
   dom0 is denied by default and the report rightly leaves `qubes.ReceiveUpdates` alone.

Status: plausible and worth the real-hardware test the report describes; not a finding yet.

---

## 3. PAM session and login shell for root / `nogui:` calls

Code confirmed: `agent/qrexec-agent.c:232` `pam_start("qrexec")`, `:253` `pam_open_session`, `:313`
`exec_qubes_rpc2(..., true)`, `libqrexec/exec.c:177` `"-lc"`, `exec.c:477-482`
`qrexec_cmd_use_fork_server()`; `qubes.USB.config` has `force-user='root'`.

Is the openQA number from real hardware and current versions?
- Real hardware: yes. Job 207962: `BACKEND = generalhw`, `MACHINE = hw1`, `WORKER_CLASS = hw1`.
  The result file holds seconds per 500 calls (`tests/qrexec_perf.py:120`), e.g.
  `fedora-44-xfce_exec-root 40.597` = 81.2 ms per call.
- The "10 devel jobs" are the 10 passed jobs of flavor `pull-requests` on `VERSION = devel`
  (205719, 205759, 206022, 206254, 206346, 206457, 206829, 207463, 207662, 207962). My medians over
  them match the report within 0.3 ms. Each of these builds is **Qubes 4.4-devel with 16 to 19
  unmerged pull requests applied**. They are not Qubes 4.3 and not release packages.
- **The R4.3 jobs on the same machine are about twice as slow** (same test, same 500 iterations in
  the installed R4.3 test file; ms per call, socket / exec / exec-root):

  | job (hw1) | fedora-44-xfce | debian-13-xfce | whonix-gateway-18 | whonix-workstation-18 |
  |---|---|---|---|---|
  | 205819, 4.3 kernel | 19.3 / 30.0 / 147.5 | 17.9 / 26.2 / 57.2 | 20.6 / 27.9 / 95.0 | 20.0 / 28.0 / 132.5 |
  | 206378, 4.3 update | 16.5 / 27.5 / 141.6 | 16.8 / 26.0 / 54.5 | 19.9 / 27.2 / 91.3 | 21.2 / 28.7 / 123.1 |
  | 207530, 4.3 update | 17.5 / 29.1 / 141.6 | 17.6 / 27.4 / 55.1 | 18.8 / 24.2 / 90.5 | 22.6 / 27.1 / 124.3 |
  | report (4.4-devel PR jobs, median of 10) | 15.6 / 20.0 / 76.3 | 15.7 / 19.4 / 37.2 | 16.3 / 23.0 / 62.3 | 18.7 / 21.9 / 65.8 |

  So for Qubes 4.3 on `hw1` the extra cost of a root call on Fedora 44 is about **+112 to +118 ms**,
  not "+55 to 60 ms" (Debian 13 about +28 to +31, Whonix 18 about +63 to +105). I did not find the
  cause of the 4.3/devel gap: no commit to `agent/qrexec-agent.c` or `libqrexec/exec.c` since 4.3
  explains it, and the fork-server path differs too (28 against 20 ms), which points to something
  general (kernel, systemd, Xen or template packages). Find the cause before quoting either number
  upstream; part of this finding may already be improved in devel.
- The reviewer's own machine (R4.3, much faster CPU): one journal timeline, 77.6 ms for one root
  call. Arithmetic of the timeline is right (32.7 ms to session open, 43.4 ms service plus shell).
  It is a single sample.

Other checks: `sudo journalctl -b` here shows exactly 8 qrexec PAM sessions (7 root, 1 user) in 8
days 5 hours of uptime; `sh -c true` 0.9 ms against `sh -lc true` 26.8 ms (median of 20, p90 45.9)
re-measured here; `/etc/profile:48` does call `hostnamectl --transient`. This disposable is an
agent work machine, so "8 in 8 days" says little about a normal desktop; the "low impact" rating
stands anyway. No patch is proposed, so there is nothing to vet for security; the report's
warning that both options change per-call session semantics is right.

---

## 4. tinyproxy 2 KiB buffer: CONFIRMED, low impact

`qubes-rpc/Makefile:104` (`/dev/tcp/127.0.0.1/8082` link), tinyproxy 1.11.2 `src/buffer.c:211`
`READ_BUFFER_SIZE (1024 * 2)`, Fedora 44 ships `tinyproxy-1.11.2-8.fc44`, latest release 1.11.3 of
2026-03-07: all confirmed. Arithmetic: 256 MiB / 2 KiB = 131 072 reads, 393 276 syscalls,
1.57 million per GiB, 306 MB/s, about 1.5 CPU-s per GiB: consistent with `logs/tinyproxy-lab.txt`.
Nit: GitHub gives commit 41e5b88c47 a commit date of 2026-11-09 (the report says 2026-07-30).
Lab-only loopback numbers; updates are network-bound; no Qubes change proposed. Nothing to refute.

---

## 5. qubes.WaitForSession twice per GUI app launch

Code confirmed:
- `qubesappmenus/receive.py:270-271`: `Exec=qvm-run -q -a --service -- %VMNAME% qubes.StartApp+NAME`.
- `qubesadmin/tools/qvm_run.py:432-446`: a separate `vm.run_service("qubes.WaitForSession")` whenever
  `args.gui` is true and the target is not a disposable, also for `--service`.
- `qubes.StartApp.config`: `wait-for-session=1`; `agent/qrexec-agent.c:631` then calls
  `wait_for_session_maybe()` (`:552-591`), which forks and execs the script as the agent's user
  (root) on every such call (`libqrexec/exec.c:931-949`). There is no "session already up" flag;
  when the waiter exits with any status the queued calls proceed (`qrexec-agent.c:814-827`).
- The same code is in the installed R4.3 client (lab dom0, qubes-core-admin-client 4.3.36,
  `qvm_run.py:426`).

Corrections:
1. **The lab did not measure the dom0-side call.** `has_gui()` needs `DISPLAY`
   (`qvm_run.py:305-311`). `ssh dom0 'echo DISPLAY=${DISPLAY-unset}'` prints `DISPLAY=unset`, and
   `scripts/lat2.py` does not set it. So the variant labelled "qvm-run (gui) --service
   test.EchoWfs" ran with `args.gui` false and made no separate WaitForSession call. The log agrees:
   it is +50 ms over the `--no-gui` variant, exactly the agent-side cost alone (55 to 105 ms).
   The "one extra qrexec call (~20 ms)" is borrowed from openQA qube-to-qube calls; the dom0-side
   half has **no measurement anywhere**. "~30 ms per app launch" is an estimate, not a result.
   Agent-side script cost on real hardware re-measured here: 6.5 ms median (20 runs, as user).
2. **The two waits are not the same thing.** The script ends with
   `systemctl --user --wait --quiet is-system-running` under `set -eu`. Run by the agent as root
   with no session it fails ("Failed to connect to user scope bus": 3 such lines in this qube's
   journal, confirmed) and the script exits non-zero, which the agent ignores. Run through
   `qvm-run` as the user it works. So today the dom0-side call is the only one that really waits
   for the user session to finish starting.
   - Option "qvm-run skips its call for `--service`": removes the only working wait. An app started
     from the menu while the qube boots could then run before the user session is ready.
     Not a security change, but a behaviour regression unless the agent-side wait is fixed first.
   - Option "agent checks the fork-server socket instead of running the script": must keep the
     script's `/qubes-gui-enabled` test (line 4). Without it, calls in qubes with the GUI disabled,
     where no fork server exists, would wait forever. It would also make the present failure of the
     systemd wait permanent; upstream may prefer to repair it.
3. The failing root `systemctl --user` in the agent-side wait is worth reporting upstream on its
   own as a plain bug. No security impact demonstrated.

Impact stays small (tens of ms on a launch that takes hundreds). Security: no dom0 validation or
policy is involved in either option.

---

## Point 5 of the task: end-to-end speed-up claims without evidence

- The report does not claim a lab speed-up, and prints the lab run that shows none. Good.
- Still to fix: (a) ranked table row 1, "after the fix 1.7 to 2.4 GB/s", reads like a copy speed
  but is a same-qube endpoint microbenchmark on the most favourable zlib and CPU; (b) row 2,
  "large copies could go up to ~3x faster", and section 2, "could approach ~1 GB/s", are
  projections with no qvm-copy measurement; (c) Finding 5's "~30 ms per launch on real HW" has no
  measurement of its larger half; (d) Finding 3's headline number is for 4.4-devel PR builds.
- What is actually demonstrated: identical CRC values (real binaries, two zlib-ng versions plus
  zlib 1.3); 13x to 15x fewer syscalls (lab strace, real binaries); about 3.6 CPU-s less per GiB
  for the two endpoints (real-hardware microbenchmark); interoperability of a patched receiver
  with a stock dom0 sender (lab, live).

## What I could not verify

- The negative-control output (not in the logs; `pb-qrx-1` is gone and the lab is overloaded).
- Any end-to-end effect on real hardware (this qube cannot copy to another qube without a prompt).
- That zlib-ng touches no file on first use (inferred from lab strace counts only).
- The cause of the R4.3 against 4.4-devel difference in the openQA root-call numbers.
- "Checked, no problem found" items were not re-measured; the cited `unpack.c:388` `syncfs()` and
  the `/dev/tcp` links exist.
