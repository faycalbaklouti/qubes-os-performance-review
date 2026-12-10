# xen-blkback series v3 on bare-metal Qubes OS R4.3.2: results

REAL HW (bare metal, rented server), dom0 as the disk backend, 2026-12-10 19:50-21:46 UTC.

## Result

With dom0 as the backend, the patched driver stops idle disk rings from waking up. Over 80 rings, in two interleaved runs per arm, steady-state wake-ups per ring thread fell from 9.62 to 0.020 per second (from 769.6 to 1.6 per second for the 80 threads together). These figures count the ring threads only. The patch also adds one size poll for the whole backend, by design about 10 wake-ups per second. This run did not measure the poll on its own; it is part of the dom0-wide figures below. The rings of the private, volatile and modules disks never woke at all, and all remaining wake-ups were on root-disk rings. The run recorded no request counts, so it cannot split those into guest I/O and the timed wake-ups the patch makes before a grant expires.

On the CPU side:
- the six physical CPUs entered an idle state 45% less often (2,892 → 1,577 times per second in total, from Xen's C-state transition counters), so they were woken that much less often;
- dom0 context switches fell from 1,938 to 546 per second;
- CPU 0, the only core that Xen lets go deeper than C1 on this host, spent 29% instead of 5% of its time in C3.

The patched driver passed every functional test this host allows, with the same outcome as stock and only the intended differences:
- checksummed I/O;
- parameter changes and online `qvm-volume resize` while the rings slept (16 idle rings; 4 on the resized disk);
- `qvm-block` attach/detach;
- HVM qubes with stubdomains, and disposables;
- memory pressure in dom0;
- a hostile userspace frontend.

dom0's kernel log showed no warning or oops during the run, apart from two expected lines: the notice for the first unsigned kit module and the stock freezer failure of test (g). The evidence has two parts. The per-test `dmesg.txt` files are raw, but they leave out the time between tests (40 s to under 4 minutes each, once about 14 minutes), when the modules were swapped and the qubes restarted. For the whole run there is only the count in `RESTORE-PROOF.txt`, made with the kit's pattern list. That list has no pattern for I/O errors, and the full kernel journal was not saved. The per-test logs contain no I/O error line, and every guest checksum matched.

**Patch 1/2 (freezer).** The freezer problem reproduced with dom0 as the backend. With the stock module, a qube that published a bogus ring index halted dom0's ring thread, and dom0's freezer then failed after 20 s ("1 tasks refusing to freeze"). With patch 1, alone or in the series, the freeze completed while the ring stayed halted.

**Not tested here:**
- real S3 suspend: the server has none;
- a debug kernel: not booted, as the rules for this shared server forbid changing the dom0 kernel;
- `kernel-latest` 7.3.x: not installed, and installing it is forbidden;
- the pvgrub hand-over: no `pvgrub2-pvh` in dom0;
- package C-state residency and power: Xen reports no package counters for this CPU, and there is no power meter;
- mainline at run time: the series ran only on 6.18.64. Between 6.18.64 and mainline 07aa4b02 the three driver files differ by 31 diff lines (allocation helpers, a barrier in `xen_blk_drain_io()`, a device reference taken in `connect_ring()`). The series applies to both; on mainline only `blkback.o` and `xenbus.o` were compiled;
- the halted ring on one of a qube's own disks: test (g) used a loop device attached from dom0.

## The conditions of platform.md section 1.8

| # | Condition | Verdict here | Evidence |
|---|---|---|---|
| 1 | dom0 as the backend: qube start/stop and disposables | PASS | 17 qubes were started 4 times and stopped 4 times in (a), plus every swap; 3 disposables per arm in (e), all checksums OK, no ring left |
| 1 | HVM qubes with stubdomains | PASS | (e): 3/3 start/stop cycles per arm, 8 guest + 4 stubdomain rings, 0 left after shutdown |
| 1 | pvgrub and stubdomain hand-overs that reconnect with a different ring count | pvgrub: not tested here. Reconnects with a changing ring count: PASS | No `/var/lib/qubes/vm-kernels/pvgrub2-pvh` in dom0, and installing `grub2-xen-pvh` would change GRUB packages, which the rules for this shared server forbid. (g): 100 reconnects alternating 1 and 2 rings, with the over-limit request refused, in every arm |
| 1 | `qvm-volume resize` of a running qube | PASS | (c): new size published 0.193 s after the command in both arms; the qube's `/rw` grew |
| 1 | `qvm-block attach/detach` | PASS | (d): 10/10 cycles per arm, checksums equal in qube and dom0, nothing left after detach |
| 2 | Real S3 suspend and resume, idle and under I/O | Not tested here | (h): no `_S3_` object in the ACPI tables, and dom0 offers only `s2idle`. The server cannot do S3 |
| 3 | 70-80 rings including 4-vCPU qubes, with a parameter write and a resize while all rings are idle | PASS for 80 rings (a). Parameter write and resize: PASS with 16 idle rings (c), not with all 80 at once | (a) used 80 rings including a 4-vCPU qube; (c) ran the parameter writes and the resize with one 4-vCPU qube (16 rings) |
| 4 | Memory pressure in a loaded dom0 (the shrinker now wakes rings) | PASS | (f): `drop_caches` kicked the idle rings whose page pool was not empty (19 at the first write, 1 at the second). During the 2.7 GiB allocation under I/O the shrinker callback ran 1480 times and kicked no ring, so a kick during I/O was not exercised. I/O stayed correct and the rings went back to sleep (1.0 wake-ups/s for 20 rings). The patched arm saw less reclaim than the stock arm (62,834 against 454,000 pages scanned by kswapd): the stock arm ran first and had emptied most of dom0's page cache |
| 5 | A debug kernel (KASAN, lockdep, `CONFIG_DEBUG_ATOMIC_SLEEP`) running the reconnect stress | Not tested here | The kit builds the debug kernel, but the rules for this shared server forbid changing the dom0 kernel, so it was not installed or booted. The reconnect stress ran on the production kernel (g) |
| 6 | Build and run on 7.3.x (`kernel-latest`) | Build: PASS (kit, 7.3.5-1 and 7.3.7-1, 0 warnings). Run: not tested here | `kernel-latest` is not installed on this host, and the rules for this shared server forbid changing the dom0 kernel package set |
| 7 | Real-hardware numbers for the benefit: wake-ups and package C-state residency | Wake-ups: measured (a). Package C-states: not available here | Xen 4.19 reads no package residency counters for this CPU (model 167), and gives deep C-states only to CPU 0. Per-CPU C-states and physical-CPU idle entries are reported instead |
| 8 | The freezer fix (patch 1) with dom0 as the backend, then real S3 | dom0-backend part: PASS (failure reproduced with stock, fixed by p1 and the series). Real S3: not tested here | (g) and (h) |
| 9 | A `Signed-off-by:` from the submitter | Not a test | For whoever sends the series |
| 10 | The round-2 lab tests repeated with v3: resize, memory-pressure kicks, freezer, hostile frontend | PASS, now with dom0 as the backend | (c), (f), (g) |

## How it was run

### Host
REAL HW (bare metal, rented server). The host was used exclusively by this run from 19:50 to 21:46 UTC on 2026-12-10.

| Item | Value |
|---|---|
| Machine | OVH RISE-1: GIGABYTE MX33-BS1-V1 (BIOS F14), Intel Xeon E-2386G (model 167, 6 cores; Xen `smt=off`, so 6 physical CPUs numbered 0, 2, 4, 6, 8, 10), 32 GiB ECC, NVMe |
| Xen | 4.19.6-7.fc41, credit2, cpufreq driver `hwp`, turbo on; command line `console=com1,vga ... dom0_mem=min:1024M dom0_mem=max:4096M ucode=scan smt=off gnttab_max_frames=2048 gnttab_max_maptrack_frames=4096 no-real-mode edd=off` |
| dom0 | Qubes OS R4.3.2, kernel 6.18.64-1.qubes.fc41 (6 vCPUs, about 3.9 GiB), qubes-core-dom0 4.3.53, qubes-core-dom0-linux 4.3.26, qubes-gui-daemon 4.3.20; module signatures not enforced, lockdown none, SELinux disabled |
| Qubes | template fedora-44-xfce (VM kernel 6.18.64-1.fc41 from dom0); no sys-net, so qubes have no network |
| blkback parameters | `max_queues=6`, `persistent_grant_unused_seconds=60`, `max_persistent_grants=1056`, `max_buffer_pages=1024`, `feature_persistent=Y` (defaults; unchanged after every test) |

### Modules (dom0 kernel 6.18.64-1.qubes.fc41.x86_64)
| Arm | What | sha256 | Identified at runtime by |
|---|---|---|---|
| distro | signed module from `kernel-modules-6.18.64-1.qubes.fc41`, loaded at boot | 413fffcd59f5fe6dc173ade8800dc0a05c82e23204aa33c7591e7fe0846ac028 | no `version`, taint empty |
| stock | upstream 6.18.64 source, rebuilt by the kit like the others | da8a96717abfb6ab67ccb9dd3aa20adcbd975cbfa436e573c18aac02f94df5a9 | `version` bbkit-stock |
| p1 | stock + patch 1/2 (halted ring freezable) | d1b78127a8a0a1dbbd836b6d0e51f5effb7a0c991a3cb2873808e5ada592dfa2 | `version` bbkit-p1 |
| patched | stock + series v3 (both patches) | 7229ad9e7af00f91e83b593a46243523bb4f1d909c8024acd166d8c9a4ade374 | `version` bbkit-patched |

### Kit changes made for this host (before the first test)
These came from host facts the dry runs could not show. No test result was used to make them.
- `kit/bin/bbkit`: optional `BBKIT_SSH_CONFIG` (adds `ssh -F`), so the driver on the AWS host uses the dom0 key and known_hosts from the host notes (`run-host/ssh_config`).
- `kit/dom0/preflight.sh`: FAIL unless `/run/qubes` is 2770 root:qubes and no qube other than dom0 runs; checks the template update service is idle, as the host notes ask.
- `kit/dom0/restore.sh`: the restore checklist also requires `/run/qubes` 2770 root:qubes, no qube running besides dom0, and `rpm -V` of the package that owns the loaded `xen-blkback.ko` with no changed files; it prints `qvm-ls` and `xl list`.
- the test frontend of test (g), not published (cycle scenario): the connect that must be refused now asks for the backend's `multi-queue-max-queues` + 1 rings. Before, it asked for 4, which was over the limit only for the 2-vCPU backend qube of the lab; dom0 here allows 6.
- `kit/dom0/lib.sh`: kit qubes get 600 MiB instead of 400. Memory balancing is off for them, so they keep exactly this amount.
- `analysis/abtable.py`: idle entries of the physical CPUs (xenpm transitions), CPU 0's C2/C3 shares (only CPU 0 has them on this host), C-state means only over states every CPU has, and `--from-window`.

### Kit fixes made during the run (each step re-run afterwards)
- **After test a: restore checklist.** It printed `HOST STOCK: NO` because of two faulty checks; no leftover state was involved.
  - The ftrace check counted the kernel's own `#### all functions enabled ####` line, which an empty filter shows, as a filter entry.
  - `rpm -V kernel-modules` flags mtime-only ('T') changes of five depmod index files (`modules.builtin.bin` etc.). They were written at 11:16 UTC, when the package was installed, eight hours before this run started; the loaded `xen-blkback.ko` equals the RPM digest.
  - Fix: ignore `#` lines; require the on-disk module to equal the RPM digest and no `rpm -V` line for it; print the rest as INFO. Restore re-run: `HOST STOCK: yes`. Test a's data is unaffected.
- **Test b, attempt 1: the qube-side checker exited before reporting.** In both arms the per-qube output was empty.
  - Cause: `io-check.sh` runs under `set -o pipefail` and listed files with `find ... | head -300`. On a real fedora-44-xfce qube `find` gets SIGPIPE, and the script exits silently after its O_DIRECT and buffered phases but before printing `IO-RESULT`. The dry-run container had too few files to trigger this.
  - Fix: `awk 'NR <= 300'` instead of `head`. The background `qrun` subshells of tests b, f and g now record their rc even when the command fails; before, errexit, inherited by the subshell, dropped the rc line. `lib.sh` reads `/proc/<pid>` files with stderr redirected first, so a thread that exits mid-scan no longer prints "No such file".
  - No MISMATCH line was printed, and the dom0 kernel log showed no problem in either arm. Test b was re-run in full.
- **Test f, attempt 1: `qvm-start bbtest-01 failed` in both arms.** `t-f-mempressure.sh` started its I/O qubes without creating them. It relied on qubes left by earlier tests, but every script's restore removes them. Nothing reached blkback (0 kernel problem lines; restore `HOST STOCK: yes`).
  - Fix: create them like test b does (`bbtest-01` with 4 vCPUs, `bbtest-02` with 1), then wait 90 s, so that the boot I/O grants expire and the rings are idle before the first `drop_caches`. Test f was re-run in full.
- **Test g, before its first run: reporting only.** The reconnect and stall results counted all rings of the test qube, including its own 8 disk rings. They now count only the rings of the attached vbd, found by its `dev` node in xenstore, and the usage text says the refused connect asks for the backend maximum + 1.

`bbkit push` checked these sha256 sums on dom0 before every script, and each swap checked the sum again before `insmod`. dom0 recorded the kit's version string after each load, not the loaded module's `srcversion`. The two patch files of the send kit are diffs against 6.18.64. Applied with `patch -F0` to the files of the signed `linux-6.18.64.tar.xz` they give exactly `src-p1` and `src-patched`, and a rebuild from those trees has the same `srcversion` and the same `.text` bytes as the `p1` and `patched` modules above. The A/B compares `stock` with `patched`: both are built the same way from the same tree. Each swap stopped every qube, unloaded `xen_blkback`, `insmod`ed the arm from `/root/bbkit`, and restarted the qubes that had been running. Nothing under `/lib/modules`, the initramfs, GRUB or Xen was changed.

## (a) Idle wake-ups per ring, and what the CPUs did

**Setup.** 17 throwaway qubes (`bbtest-01` to `bbtest-17`, fedora-44-xfce, 600 MiB each, no network):
- `bbtest-01` has 4 vCPUs (4 disks × 4 queues = 16 multi-queue rings); the other 16 have 1 vCPU (4 rings each).
- That gives 80 rings in dom0. 20 qubes would have meant at least 80 rings even without a 4-vCPU qube, so I used 17 qubes to stay at the 70-80 rings the test plan and condition 3 ask for.
- No other qube ran (no sys-net or sys-firewall exists on this host).

**Procedure.** Order stock, patched, stock, patched (4 runs, 2 per arm). Each swap stopped and restarted all 17 qubes. After the qubes were up, the kit waited 180 s, then took five 60 s windows.

**Per window it recorded:**
- `voluntary_ctxt_switches` + `nonvoluntary_ctxt_switches` of every ring thread from `/proc/<pid>/status`: the kernel's own count of wake-ups;
- `xenpm get-cpuidle-states` at both ends, plus a `xenpm start 60` capture;
- `/proc/stat` (dom0 context switches) and `/proc/interrupts`.

Windows 1-2 of every run still contain I/O of the freshly started qubes on their root disks (`xvda`), so the steady-state table uses windows 3-5. Tables for all windows are in `results/perf2bm-dom0/tables/`.

### Steady state (windows 3-5), per run
| Run | Module | Rings | Wake-ups/s per ring: mean | median | p95 | max | All 80 rings, wake-ups/s | dom0 context switches/s |
|---|---|---|---|---|---|---|---|---|
| stock-1 | stock | 80 | 9.621 | 9.614 | 9.631 | 9.980 | 769.7 | 1962 |
| patched-2 | patched | 80 | 0.020 | 0.000 | 0.104 | 0.399 | 1.6 | 554 |
| stock-3 | stock | 80 | 9.620 | 9.615 | 9.632 | 9.798 | 769.6 | 1913 |
| patched-4 | patched | 80 | 0.020 | 0.000 | 0.105 | 0.399 | 1.6 | 538 |

### Steady state, per arm: mean (min-max over the 6 windows of 2 runs)
| Metric | stock | patched |
|---|---|---|
| Wake-ups/s per ring | 9.621 (9.615-9.633) | 0.020 (0.006-0.045) |
| All 80 rings, wake-ups/s | 769.6 (769.2-770.6) | 1.6 (0.5-3.6) |
| Rings with no wake-up in a 60 s window | 0% (0-0) | 89% (81-94) |
| Busiest ring, wake-ups/s | 9.72 (9.63-9.98) | 0.24 (0.10-0.40) |
| 1-vCPU qubes, wake-ups/s per ring | 9.621 (9.615-9.637) | 0.024 (0.007-0.056) |
| 4-vCPU qube (multi-queue), wake-ups/s per ring | 9.618 (9.614-9.630) | 0.005 (0.000-0.015) |
| dom0 context switches/s | 1938 (1865-2002) | 546 (522-575) |
| Physical CPU idle entries/s, all 6 CPUs (xenpm C-state transitions) | 2892 (2737-3106) | 1577 (1504-1639) |
| Busy share (C0), mean over the 6 CPUs, % | 3.93 (3.76-4.08) | 2.48 (2.35-2.66) |
| CPU 0 in C1, % of time | 49.2 (46.7-50.8) | 21.1 (16.2-25.5) |
| CPU 0 in C2, % of time (ranges overlap) | 41.9 (37.8-46.6) | 47.4 (43.1-51.1) |
| CPU 0 in C3 (deepest), % of time | 5.0 (1.0-8.4) | 29.4 (22.7-37.3) |
| dom0 "CAL" function-call IPIs/s (run 1 / run 2) | 688 / 670 | 193 / 186 |
| dom0 timer interrupts/s per vCPU (range over the 6 vCPUs and both runs) | 174-198 | 63-83 |

The 6 windows per arm are 3 consecutive windows from each of 2 runs, so there are 2 independent runs per arm, not 6. For CPU 0's C3 share the run means are 8.1% and 1.8% on stock, 26.7% and 32.1% on patched.

### Steady state, per disk: wake-ups/s per ring, mean (min-max over ring-windows), windows with 0 wake-ups
| Qube vCPUs | Disk | stock | patched |
|---|---|---|---|
| 1 | xvda (root) | 9.638 (9.599-9.980), 0/96 | 0.097 (0.000-0.399), 51/96 |
| 1 | xvdb (private) | 9.615 (9.613-9.631), 0/96 | 0.000, 96/96 |
| 1 | xvdc (volatile) | 9.616 (9.613-9.632), 0/96 | 0.000, 96/96 |
| 1 | xvdd (modules) | 9.616 (9.613-9.648), 0/96 | 0.000, 96/96 |
| 4 | xvda | 9.624 (9.613-9.782), 0/24 | 0.019 (0.000-0.100), 18/24 |
| 4 | xvdb | 9.616 (9.613-9.632), 0/24 | 0.000, 24/24 |
| 4 | xvdc | 9.614 (9.613-9.615), 0/24 | 0.000, 24/24 |
| 4 | xvdd | 9.617 (9.613-9.632), 0/24 | 0.000, 24/24 |

### All 5 windows (includes the post-boot I/O)
| Metric | stock (2 runs, 10 windows) | patched (2 runs, 10 windows) |
|---|---|---|
| Wake-ups/s per ring | 10.70 (9.62-12.96) | 1.00 (0.006-3.37) |
| All 80 rings, wake-ups/s | 856.0 (769.2-1036.6) | 79.8 (0.5-269.7) |
| Physical CPU idle entries/s (ranges overlap) | 3309 (2737-4218) | 1982 (1504-2998) |
| CPU 0 in C3, % of time | 5.1 (1.0-11.4) | 28.3 (21.5-37.3) |

In windows 1-2, the root-disk rings of the 1-vCPU qubes carry real I/O: up to 30 wake-ups/s on the patched module and 39 on stock. Stock adds its 9.6 timer wake-ups to that; patched adds nothing. With all 5 windows the idle-entry ranges overlap, so the 45% reduction holds for the steady-state windows only.

### C-states on this host
The test plan asked for package C-state residency from `xenpm`. This host gives none:
- Xen 4.19 reads the package and core residency counters only for a list of CPU models (`do_get_hw_residencies()` in `xen/arch/x86/acpi/cpu_idle.c`), and the E-2386G (family 6, model 167) is not in it. `xenpm` therefore prints no `pc`/`cc` lines.
- Xen also has deep C-states only for CPU 0: `xenpm get-cpuidle-states` lists C0-C3 for CPU 0 and only C0-C1 for CPUs 2-10. The dom0 boot log shows `xen_acpi_processor: Uploading Xen processor PM info`; why the other cores got only C1 was not investigated, and I changed no Xen or dom0 boot setting.

So the CPU-side effect shows up as three things:
- fewer idle exits of the physical CPUs (−45%);
- less busy time (C0 3.9% → 2.5%);
- CPU 0, the one core that can go deeper, spending 29% instead of 5% of its time in C3.

No power or package-level number is claimed.

## Functional tests with dom0 as the backend (b-g)

Each script ran stock first, then patched (p1 too for g). Every swap stopped and restarted the qubes. Every script ended with the kit's restore, which printed `HOST STOCK: yes` each time; the full restore checklists are in `results/perf2bm-dom0/2026*-restore/log.txt`. "Kernel problem lines" counts dom0 `dmesg` lines matching BUG, WARNING, Oops, hung task, KASAN/KFENCE/UBSAN, lockdep, "sleeping function called from invalid context", refusing to freeze, or blkback errors, during the run.

### (b) Checksummed I/O
Three qubes: `bbtest-01` (4 vCPUs) and two with 1 vCPU. Each ran `io-check.sh` at the same time, with one writer per vCPU pinned with `taskset`, so that every ring carried I/O:
- 64 MiB per vCPU written with O_DIRECT + fsync, caches dropped, read back with O_DIRECT, sha256 compared;
- the same through the page cache;
- 300 files of the root disk re-read and compared after a cache drop.

| Arm | Qubes reporting | Checks OK / bad | xvdb rings with traffic | Ring wake-ups per 10 s after the I/O (24 rings of the 3 qubes, 12 intervals) | Kernel problem lines |
|---|---|---|---|---|---|
| stock | 3/3 | 15 / 0 | 6/6 | 2316-2659 in 11 intervals; 2259 in the one interval whose sample has only 23 of the 24 rings | 0 |
| patched | 3/3 | 15 / 0 | 6/6 | 0-279 (279, 172, 92, 55, 1, 123, 25, 12, 74, 18, 0, 33) | 0 |

After the I/O, the patched rings woke for the grant purge, with a burst about 60 s after the I/O when the unused grants expired, plus some guest I/O. Stock adds its 9.6 timer wake-ups per ring.

### (c) Parameter changes and online resize while the rings are idle
`bbtest-01` (4 vCPUs, 16 rings), ftrace on the blkback functions (trace clock `boot`):
1. 8 MiB O_DIRECT read per vCPU from `xvdb`, then `persistent_grant_unused_seconds` 60 → 20 at 6.08 s, and back to 60 afterwards.
2. 70 s idle, then `max_buffer_pages` rewritten with its own value.
3. 70 s idle, then `qvm-volume resize bbtest-01:private +1 GiB`.

| Check | stock | patched |
|---|---|---|
| Wake-ups/s of all rings just before the write | 162 | 5.3 |
| `xen_blkif_kick_all` calls (one per parameter write) | - (not in stock) | 2 |
| Unmap work at the moment of the write (grants already older than 20 s) | 0 (none was older yet) | 12, all at 6.081 s |
| Unmap of the test I/O's grants, seconds after the I/O (timeout 20 s) | 19.26-20.48 (14 runs of the unmap work in 19.5-21 s) | 19.58-20.06 (8 runs) |
| `max_buffer_pages` rewrite: rings woken within 2 s | 16/16 (they wake every 100 ms anyway) | 16/16, `xen_blkif_ring_kick` ×16 |
| Resize: backend publishes the new size, s after `qvm-volume resize` started (1 run per arm; the kit probes xenstore every 20 ms or more, so the two arms are equal only to that step) | 0.193 | 0.193 |
| Resize: frontend sectors, `/rw` size | 4194304 → 6291456, 1946 → 2954 MiB | 6291456 → 8388608, 2954 → 3960 MiB |
| `VBD Resize` log lines / ring kicks by the size poll | 1 / - | 2 / 4 |
| Kernel problem lines | 0 | 0 |

The patched resize woke all 4 rings of the disk, and 2 of them logged the resize. The patch's commit message lists this as a bounded extra ("each of them may write the new size to xenstore, as can happen today when the rings race").

### (d) qvm-block attach/detach
A 256 MiB loop device in dom0 (`/var/tmp`) was attached to `bbtest-01` (4 vCPUs) 10 times per arm. Each cycle:
- wrote 16 MiB per vCPU with O_DIRECT in the qube;
- compared the qube's sha256 with a re-read in the qube and with dom0's read of the loop device;
- detached, then checked that the ring threads and the backend xenstore node were gone.

| Arm | Cycles good | Rings per attach | Attach, s (min-median-max) | Detach, s | Wake-ups of the attached disk's rings in 10 s after 70 s idle | Kernel problem lines |
|---|---|---|---|---|---|---|
| stock | 10/10 | 4 | 0.27-0.31-0.32 | 0.11-0.11-0.12 | 385 | 0 |
| patched | 10/10 | 4 | 0.27-0.30-0.32 | 0.11-0.11-0.12 | 0 | 0 |

### (e) HVM qube with a stubdomain, disposables, pvgrub
- **HVM.** `bbtest-hvm` (fedora-44-xfce, `virt_mode hvm`, 2 vCPUs, 800 MiB), started and stopped 3 times per arm. While it runs, dom0 serves its 4 disks to the guest (2 rings each = 8) and to its stubdomain (1 ring each = 4).
- **Disposables.** 3 per arm, from `default-dvm` (2 vCPUs), each running `io-check.sh`.
- **pvgrub hand-over.** Not run: dom0 has no `/var/lib/qubes/vm-kernels/pvgrub2-pvh` (`grub2-xen-pvh` is not installed). The rules for this shared server forbid changing GRUB and dom0's packages, so I did not install it.

| Arm | HVM cycles good | Rings: guest + stubdomain | I/O checks per cycle | Rings or backend nodes left after shutdown | Disposable cycles good | Kernel problem lines |
|---|---|---|---|---|---|---|
| stock | 3/3 | 8 + 4 | 5/5 OK | 0 | 3/3 (5/5 OK each, no ring left) | 0 |
| patched | 3/3 | 8 + 4 | 5/5 OK | 0 | 3/3 (5/5 OK each, no ring left) | 0 |

### (f) Memory pressure in dom0
`bbtest-01` (4 vCPUs) and `bbtest-02` (1 vCPU), 20 rings, idle for 90 s first. ftrace counted `reclaim_memory` (the backend shrinker callback) and `xen_blkif_ring_kick`. The test had three phases:
1. `echo 2 > drop_caches` twice, 6 s apart, rings idle.
2. A capped allocator took dom0's MemAvailable minus 384 MiB for 30 s (oom_score_adj 1000, cgroup MemoryMax, no swap), while both qubes ran `io-check.sh` (32 MiB per vCPU).
3. 60 s later, a 30 s ring sample.

| Check | stock | patched |
|---|---|---|
| Phase 1: ring wake-ups/s (all 20 rings), `reclaim_memory` calls, ring kicks | 192.6, 64, - | 3.7, 64 (32 + 32), 20 (19 at the first `drop_caches`, 1 at the second) |
| Phase 2: memory taken, kswapd pages scanned | 2490 MiB, 454,000 | 2680 MiB, 62,834 |
| Phase 2: `reclaim_memory` calls, ring kicks | 3222, - | 1480, 0 |
| Phase 2: I/O checks OK / bad | 12 / 0 | 12 / 0 |
| Phase 3: ring wake-ups/s (all 20 rings) | 192.4 | 1.0 |
| Kernel problem lines | 0 | 0 |

With the patch, the first `drop_caches` kicked 19 of the 20 idle rings, those whose page pool was not empty, and the second kicked only 1. Nothing kept the rings awake afterwards: 1.0 wake-ups/s in total after the pressure. The reclaim and scan counts differ between the arms because dom0's page cache differed at the time; they are inputs, not results.

### (g) Hostile frontend, and the halted ring against dom0's freezer (patch 1/2)
**Setup.** A test qube (2 vCPUs) got a 64 MiB dom0 loop device with `qvm-block attach`. Instead of the qube's own block driver, a test frontend running as root in the qube drove that one disk through dom0's blkback; it refuses to touch any disk other than the kit's loop device. The guest-side reproducer is not published; it is available to the kernel maintainers on request. The order was stock, p1 (patch 1 only), patched.

**Per arm:**
1. 100 reconnects with 1 or 2 rings. Every 5th asks for one ring more than the backend allows (7; dom0 allows 6) and must be refused. Each good cycle writes and reads back a page per ring.
2. A frontend that stops reading responses in the middle of I/O and then exits without closing the disk. 70 s later, the disk's rings are sampled for 10 s.
3. A frontend that publishes an out-of-range request index, which makes the backend halt the ring. 8 s later dom0 writes `freezer` to `/sys/power/pm_test` and `freeze` to `/sys/power/state`. This freezes all dom0 tasks for 5 s and thaws them; no device or platform suspend happens. About a minute after the halt, the frontend notifies again, disconnects, reconnects with 2 rings and verifies I/O.

| Check | stock | p1 | patched |
|---|---|---|---|
| Reconnect cycles good / bad, slowest connect | 100 / 0, 0.018 s | 100 / 0, 0.019 s | 100 / 0, 0.019 s |
| 7-ring request refused, vbd rings left after the cycles | yes, 0 | yes, 0 | yes, 0 |
| Stalled vbd, 70 s later: rings, wake-ups/s in total | 2, 19.3 | 2, 19.3 (p1 has no idle-sleep change) | 2, **0.000** (rings asleep; the unmap was not traced in this test) |
| Ring halted ("Frontend provided bogus ring requests ... Halting ring processing") | yes | yes | yes |
| `echo freeze > /sys/power/state` with `pm_test=freezer` | **rc=1 (EBUSY) after 20.06 s**: "Freezing remaining freezable tasks failed after 20.006 seconds (1 tasks refusing to freeze ...)", task `281.xvdi-0` in `xen_blkif_schedule [xen_blkback]` | **rc=0 after 5.15 s** (5 s is the test wait): "Freezing remaining freezable tasks completed (elapsed 0.080 seconds)" | **rc=0 after 5.06 s**: "Freezing remaining freezable tasks completed (elapsed 0.001 seconds)" |
| Responses after the bogus index (60 s later) | 0 (ring stays halted) | 0 (ring stays halted) | 0 (ring stays halted) |
| Frontend disconnect, reconnect with 2 rings, verified I/O after the thaw | OK | OK | OK |
| Kernel problem lines other than the expected freezer failure | 0 | 0 (the kit's case-insensitive search counted "PM: suspend debug: Waiting for 5 second(s)." because of "BUG:") | 0 |

**What (g) shows.** On this real host, with dom0 as the backend:
- the stock driver lets a halted ring block dom0's freezer for the whole 20 s freeze timeout, after which the freeze is aborted;
- patch 1 removes that, and the series keeps the fix;
- the ring stays halted after the thaw, as patch 1 intends, until the frontend disconnects; the reconnect then works.

For the setup above:
- dom0 attached the loop device to the qube;
- the qube's own block driver did not use it;
- the test frontend needed root in the qube.

These three points describe how the test was built. The run did not test whether any of them is needed, whether a qube can do the same with one of its own disks, or whether a real S3 suspend then fails the same way. No security impact is claimed beyond what the table shows.

### (h) S3 capability
`t-h-s3check.sh` reads `/sys/power`, the ACPI tables and the kernel and Xen logs, and never suspends. Its report: machine GIGABYTE MX33-BS1-V1, `/sys/power/state` = `freeze mem`, `/sys/power/mem_sleep` = `[s2idle]` (no `deep`), 0 `_S3_` objects in the DSDT/SSDT, IPMI present. Verdict: "Real S3 is NOT possible on this host: the firmware or the dom0 kernel does not offer S3."

## What this does and does not show

**It shows**, on one bare-metal server with Qubes OS R4.3.2 and dom0 as the backend:
- **Wake-ups.** The patched driver removes the periodic wake-ups of idle blkback ring threads: 9.62 → 0.020 per second per ring over 80 rings, with single-ring and multi-queue rings both affected. The spread is small: 9.615-9.633 vs 0.006-0.045 over 6 steady-state windows (2 runs) per arm. Patch 2's shared size poll, about 10 wake-ups per second by design, comes on top and was not measured on its own.
- **CPU effect.** In the steady-state windows, physical-CPU idle entries fell 45%, dom0 context switches 72%, and dom0's timer interrupts and "CAL" IPIs by roughly 60% and 70%.
- **Correctness.** All the functional paths in (b)-(g) behaved the same as stock, apart from the intended differences: the kicks, the sleeping rings, and patch 1's freezer fix.
- **Freezer.** The halted-ring freezer failure also exists with dom0 as the backend, and patch 1 fixes it.

**It does not show:**
- power or battery savings: there is no power meter, Xen reports no package C-state residency for this CPU, and only CPU 0 can use C2/C3 here;
- laptop or desktop hardware;
- real S3 suspend and resume, idle or under I/O;
- lockdep, KASAN or atomic-sleep checks: no debug kernel was booted;
- `kernel-latest` 7.3.x or mainline at runtime: the series ran on 6.18.64 only;
- 32-bit kernels, where the patch has its own timeout reasoning;
- the pvgrub hand-over;
- a resize or parameter write with all 80 rings idle (it was 16), or a ring kick from the shrinker while I/O runs;
- the halted ring on one of a qube's own disks;
- frontends other than Linux, or driver domains other than dom0;
- a long soak: each arm ran minutes, and the whole run about 2 hours;
- other templates (only fedora-44-xfce), or qubes with network: there is no sys-net here.

Run counts: (a) 2 runs per arm × 5 windows of 60 s, interleaved stock, patched, stock, patched. (b)-(f) 1 run per arm. (g) 1 run each for stock, p1 and patched. (h) 1 run. The superseded first attempts of (b) and (f) are kept under `results/perf2bm-dom0/superseded/`.

## Restore

The host is back to stock. The proof is `results/perf2bm-dom0/RESTORE-PROOF.txt`; it was written read-only at 21:46 UTC after the final `bbkit cleanup`, whose log is `run-logs/09-cleanup.log` and which printed `HOST STOCK: yes`. Every test script's own restore also printed `HOST STOCK: yes`; the checklists are in the `2026*-restore/log.txt` folders.

The proof shows:
- `qvm-ls` lists exactly default-dvm, dom0 and fedora-44-xfce, with only dom0 running; there are no kit qubes or LVs.
- The signed `xen-blkback.ko` is loaded: its sha256 equals the RPM digest 413fffcd..., there is no `version`, the module taint is empty, and the parameters are as before the run.
- `rpm -V kernel-modules` shows only mtime changes of five depmod index files, written when the package was installed at 11:16 UTC.
- `/run/qubes` is 2770 root:qubes; `pm_test` is none; ftrace is at nop with an empty filter and the `local` clock.
- No loop device, `/var/tmp/bbkit*`, `/root/bbkit`, `/run/bbkit` or bbkit unit remains, and no unit has failed.
- qubesd, qmemman, qubesdb, xenstored, xenconsoled, virtxend, sshd, NetworkManager and lightdm are active.
- `qvm-start-daemon` still has pid 2220, the same as in the restore proof of the GUI-daemon test before this run, so the desktop session survived the dom0 freezes.

Two leftovers of the test qubes were removed by hand, and the kit now does both itself:
- three xenstore nodes `/local/domain/0/error/backend/vbd/{281,282,283}`, written by blkback when it refused the 7-ring connects in (g);
- 97 `/run/qubes/guid-booting.N` files for this run's domain IDs 175-283. The 140 older ones from earlier tests were left alone.

Not restored without a reboot: the kernel's taint flags O and E (mask 12288), set when the first unsigned kit module was loaded. `systemctl reboot` clears them; the host was not rebooted. The restore proof also says nothing about dom0's memory. At the end of test (f) about 300 MiB of dom0 memory was in swap (SwapFree 12,081 MiB before the stock arm's allocation, 11,779 MiB after the patched arm's) and most of the page cache was gone (Cached 1,949 MiB before, 355 MiB after). Swap was not read again at 21:46. A reboot clears this too; until then a later test may see swap-ins in dom0.

## Files

All paths are relative to this directory.
- `results/perf2bm-dom0/`: one folder per test run, holding `log.txt` (with the RESULT lines), `env.txt`, `dmesg.txt`, `kernel-problems.txt` and the raw samples:
  - (a): `w<N>.t0/t1.{rings,cx,stat,irq,meminfo}` and `w<N>.xenpm-start.txt`;
  - (b)-(g): I/O outputs, ftrace files and frontend logs.
- `results/perf2bm-dom0/tables/`: the test (a) tables (`a-idle-all-windows.md`, `a-idle-windows-3-5.md`) and per-ring CSVs.
- `results/perf2bm-dom0/AB-TABLE.md`, `per-ring.csv`: `analysis/abtable.py` over all runs.
- `results/perf2bm-dom0/run-logs/`: the driver logs of each step, including the failed first attempts.
- `results/perf2bm-dom0/RESTORE-PROOF.txt`, `preflight-*.txt`, `swap.log`.
- To regenerate the tables: `python3 analysis/abtable.py results/perf2bm-dom0 [--from-window 3]`.

