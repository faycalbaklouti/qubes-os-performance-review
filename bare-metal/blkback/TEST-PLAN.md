# Bare-metal test plan: xen-blkback series v3 on Qubes OS R4.3.2

This plan says how to check, on a real Qubes host with dom0 as the block backend, every condition that `notes/platform.md` section 1.8 sets before the series can go into a Qubes dom0 kernel. Each condition maps to a script in this kit, or is marked "not testable on this host" with the reason.

The series:
- **Patch 1/2** makes the wait of a halted ring freezable.
- **Patch 2/2** stops idle ring threads from waking up 10 times per second.

The kit compares three builds of the same source, `stock` (no patch), `p1` (patch 1 only) and `patched` (both), and returns dom0 to the signed distro module at the end.

## Before the first run

| Item | Value on 2026-12-10 |
|---|---|
| dom0 `kernel` | 6.18.64-1 in `current`, 6.18.66-1 in `current-testing` |
| dom0 `kernel-latest` | 7.3.5-1 in `current`, 7.3.7-1 in `current-testing` |
| `security-testing` | no kernel packages at all |
| Modules in the kit | all four versions: `modules/<uname -r>/{stock,p1,patched,distro}/` |

A host updated to `current` + `security-testing` runs 6.18.64-1 (or 7.3.5-1 with `kernel-latest`). If dom0 boots any other version, build its modules first with `build/rebuild.sh <version>` (one command, about 3 minutes).

Host requirements:
- **Access:** dom0 reachable as `ssh root@<host>`.
- **Capacity:** at least 9 GiB free Xen memory for 20 test qubes of 400 MiB, and at least 4 dom0 vCPUs (otherwise no 4-ring disks).
- **Strongly recommended:** an out-of-band console (IPMI/KVM).

`kit/run/*.sh` checks the rest in `preflight` and stops on any FAIL.

## Conditions from section 1.8 and how they are tested

| # | Condition | Script | Pass looks like | On a rented server |
|---|---|---|---|---|
| 1a | dom0 as backend: normal qube start/stop and disposables | `a-idle-wakeups.sh` (starts 20 qubes under each module; every swap restarts all qubes), `e-hvm-stubdom-pvgrub.sh` part `disposable` | qubes start, `IO-RESULT bad=0`, ring count back to the baseline after each disposable | yes |
| 1b | HVM qubes with stubdomains; pvgrub and stubdomain hand-overs | `e-hvm-stubdom-pvgrub.sh` | stubdomain rings exist; after shutdown 0 ring threads and 0 backend nodes for both domains; pvgrub: xvda ring count first seen differs from the final one (GRUB's single ring, then Linux's) | HVM: yes. pvgrub: only if dom0 has `grub2-xen-pvh` and the template has an in-VM kernel and `grub.cfg`; otherwise the script reports SKIPPED with the reason |
| 1c | `qvm-volume resize` of a running qube | `c-resize-param.sh` part `resize` | `qvm_volume_rc=0`, backend publishes the new size (`backend_new_size_after_s` counts from the start of `qvm-volume resize`, so it includes the `lvextend` time; both arms poll the size every 100 ms, so stock and patched should be within about 0.1 s of each other), frontend size grows, `/rw` grows | yes |
| 1d | `qvm-block attach/detach` | `d-block-attach.sh` | every cycle good: qube, re-read and dom0 checksums equal; 0 rings and 0 backend nodes left after detach | yes |
| 2 | Real S3 suspend and resume with the Qubes suspend scripts, idle and under I/O | `h-s3-check.sh` reports whether firmware and dom0 offer S3; it never suspends | report says plainly whether S3 is possible | **Not testable on this host** unless `h` reports S3 available *and* an out-of-band console exists: a failed resume needs a power cycle. Manual procedure below |
| 3 | 70-80 rings including 4-vCPU qubes, with a parameter write and a resize while all rings are idle | `a-idle-wakeups.sh` (ring count is measured and reported), `c-resize-param.sh` parts `param-kick` and `resize` | ring count in the A/B table; `param-kick`: every ring woken once (`rings_woken_within_2s=N/N`, patched: `ring_kicks=N`) | yes. Note: 20 qubes give 80 rings only with 1 vCPU and no 4-vCPU qube. The default (19 qubes with 1 vCPU, 1 with 4) gives 92 test rings plus the system qubes' rings. `--vcpus 2` gives the Qubes default mix |
| 4 | Memory pressure in a loaded dom0 (the shrinker now wakes rings) | `f-mem-pressure.sh` | `reclaim_memory` calls seen; patched: `ring_kicks` only for rings with a non-empty page pool; I/O `bad=0`; after the pressure the ring wake-up rate is back to idle | yes |
| 5 | A debug kernel (KASAN, lockdep, `CONFIG_DEBUG_ATOMIC_SLEEP`) running the reconnect stress | `debug-kernel/build-debug-kernel.sh` (recipe and build), then `g-freezer.sh -- --no-freeze --reconnect 100 --stall 20`, `d-block-attach.sh`, `e-hvm-stubdom-pvgrub.sh` on that kernel | no lockdep, atomic-sleep, debug-objects or KFENCE report in `kernel-problems.txt` | build: yes. Boot: **unverified**. Linux 6.18 has no Xen-PV-specific KASAN setup, so the KASAN variant is not expected to boot as PV dom0. The default debug config uses lockdep + atomic sleep + debug objects + KFENCE and should boot. Boot it once with `grub2-reboot` and keep the console open |
| 6 | Build and run on 7.3.x (`kernel-latest`) | modules for 7.3.5-1 and 7.3.7-1 are built (0 warnings with `W=1 -Werror`); run: boot `kernel-latest`, `bbkit push`, then the same scripts | same pass criteria as on 6.18 | yes, after `qubes-dom0-update kernel-latest` and a reboot into it |
| 7 | Real-hardware numbers for the benefit: wake-ups and package C-state residency | `a-idle-wakeups.sh`, then `analysis/abtable.py` | `AB-TABLE.md`: mean wake-ups/s per ring (lab: 9.6 stock, 0 patched), C-state shares, package `PC*` residency | yes, if Xen exposes C-states (`preflight` checks `xenpm`). BIOS limits such as `max_cstate` are recorded but not changed |
| 8 | The freezer fix (patch 1) with dom0 as the backend, then real S3 | `g-freezer.sh -- --i-understand-dom0-freeze` (order `stock p1 patched`) | stock: `freeze_rc` not 0 after about 20 s, "refusing to freeze" (the issue reproduced with dom0 as backend); `p1` and `patched`: `freeze_rc=0`; the frontend reconnects afterwards | pm_test part: yes; it freezes dom0 user space, SSH included, for up to about 25 s. Real S3: as in row 2 |
| 9 | A `Signed-off-by:` from the submitter | none | none | not a test: the person who sends the series adds it |
| 10 | The round-2 lab tests repeated with v3: resize, memory-pressure kicks, freezer, hostile frontend | `c-resize-param.sh`, `f-mem-pressure.sh`, `g-freezer.sh` (`--reconnect 100 --stall 20` adds the hostile reconnect and stall cases of `ufront.py`) | as in rows 1c, 4 and 8; `part=reconnect`: all cycles good, the 4-ring request refused | yes |

## Suggested order

Run one script at a time. Each one restores dom0 to stock when it ends, including on error or Ctrl-C.

1. `kit/run/h-s3-check.sh root@HOST`: read-only, about 1 minute.
2. `kit/run/a-idle-wakeups.sh root@HOST`: stock, patched, stock, patched; about 15 minutes per arm.
3. `kit/run/b-io-checksums.sh`, `c-resize-param.sh`, `d-block-attach.sh`, `e-hvm-stubdom-pvgrub.sh`, `f-mem-pressure.sh`: about 10-20 minutes each.
4. `kit/run/g-freezer.sh root@HOST -- --i-understand-dom0-freeze --reconnect 100 --stall 20`: last, because it freezes dom0 user space.
5. `python3 analysis/abtable.py results/HOST` writes `AB-TABLE.md` and `per-ring.csv`.

## Real S3 by hand (only with an out-of-band console)

Real suspend is not automated, because nobody can press the power button of a rented server.

If `h-s3-check.sh` reports that firmware and kernel both offer S3 and you have a console:

1. Run `kit/bin/bbkit root@HOST swap patched`.
2. Start two kit qubes and run `kit/qube/io-check.sh` in a loop in one of them.
3. In dom0, run `systemctl suspend`. This is the Qubes suspend path; the plain kernel interface would skip the Qubes hooks.
4. Wake the machine from the console.
5. Check `dmesg` for blkback errors, verify that the I/O loop's checksums are still OK, and take one `a` window.
6. Repeat with `stock`, then run `bbkit root@HOST restore`.

Whether an RTC alarm (`rtcwake -m no`) wakes a Xen host from S3 was not checked; do not rely on it.

## Limits of this kit

- **Fairness of the comparison.** The three variants are built from the same tree with the same compiler as the distro module (gcc 14.3.1-4), with the same vermagic and the `latent_entropy` plugin that the distro build used. The stock rebuild matches the distro module function for function except `__do_block_io_op`, which is 8 bytes larger in the distro build for a reason not found (see `HANDOFF.md`). The A/B compares stock and patched builds made the same way, so that difference does not favour either side. `distro` can be added as a third arm with `--order "distro stock patched"`.
- **Measurement method.** Wake-ups are context switches of the ring threads read from `/proc` (kernel counters). Nothing in dom0 is sampled faster than once per window.
- **Taint.** Loading a kit module taints the kernel (`O`, `E`). The taint stays until the next reboot; `restore` reports it.
