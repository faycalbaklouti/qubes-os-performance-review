# Platform review: hypervisor, kernels, storage stack, backend drivers

Area: `platform`. Reviewer: anthropic/claude-opus-5-5 (subagent). Date: 2026-12-08 (round 4: see the changelog).
Scope: Xen and dom0/VM kernel settings that Qubes ships, the Linux backend
drivers in dom0 (xen-blkback, xen-netback, gntdev, gntalloc, evtchn, pciback,
balloon), the libvirt template, the stubdomain, and the storage stack (LVM
thin, dm-crypt, qube mounts, I/O scheduler).

All file:line references are at the exact versions below.

| Component | Version used for line numbers |
|---|---|
| dom0 and VM kernel in the lab | 6.18.64-1.qubes.fc41 (`uname -r` in dom0 and in the throwaway qube) |
| Linux sources | stable tag `v6.18.64` (single files from git.kernel.org). `xen_blkif_schedule()` is byte-identical in `v6.18.66`, `v7.3.7` and mainline `v7.4-rc6` (md5 of the function compared) |
| qubes-linux-kernel | `stable-6.18` @ `4d5ced8` (dom0 kernel), `main` @ `44b9a3c` (kernel-latest 7.3.7). No Qubes patch touches `drivers/block/xen-blkback` or `drivers/net/xen-netback` |
| Xen | lab: 4.19.6-6. qubes-vmm-xen tag `v4.19.6-7` (`9a0e6ec`); Xen sources tag `RELEASE-4.19.6` |
| QEMU in the stubdomain | `main` (R4.4): 11.1.3, GUI agent `9c7c030`; `release4.3` (Qubes OS 4.3): 9.0.2, GUI agent `397b35c` (qubes-vmm-xen-stubdom-linux `Makefile.vars` and `qemu/gui-agent` submodule) |
| Other Qubes repos | commits listed in `notes/upstream-commits.txt` |

Real hardware: the machine running this review (`disp4869`) is a 4-vCPU qube
on the user's real Qubes OS 4.3 (VM kernel 7.3.4-1.qubes.fc41). It can see its
own kernel, not the real dom0.

## Changelog

### Round 4 (2026-12-08), after the round-3 reviews of v3

Reviews of v3: `notes/verify-platform-gemini-r3.md` (Gemini: ready for an RFC)
and `notes/verify-platform-fable-r3.md` (Fable: no defect, ready for an RFC).

* **No code change to v3.** The two blkback patches are now exported as a
  2-patch series, the freezer fix first, because it applies to stock and
  mainline on its own:
  * 1/2: `patches/platform-linux-xen-blkback-series-v3-1of2-halted-ring-freezable.patch`
    (commit `b9befaa`, tag `blkback-halted-ring-freezable`). The same change is
    in `patches/platform-linux-xen-blkback-halted-ring-freezable.patch`, now cut
    on stock instead of on top of v3.
  * 2/2: `patches/platform-linux-xen-blkback-series-v3-2of2-idle-wakeups.patch`
    (commit `2da5439`, tag `blkback-series-v3`): the v3 code unchanged, with
    the corrected commit message. The reviewed v3 stays tagged
    `blkback-idle-v3` (`e0c6a95`).
  * Checks:
    * The series applies in order to v6.18.64, v7.3.7 and mainline
      (`platform/evidence/series-v3-apply-check.txt`).
    * Stock plus 1/2 is byte-identical to the source of the tested
      `freezable-on-stock` module.
    * The end state (v3 plus the freezer fix) builds with
      `W=1 KCFLAGS=-Werror`, 0 warnings (`platform/build/series-v3/`, module
      sha256 `771be457...`; built under a 4 GiB memory cap).
    * checkpatch reports the same items as before: the missing `Signed-off-by:`,
      the Co-authored-by trailer, and (2/2 only) the one style CHECK.
* **Wording** (commit message and this report), from Fable's round-3 review:
  * Unused grants are unmapped "within one 100 ms interval of expiry, plus the
    same timer rounding (up to ~8 ms) as stock". The 96 ms model figure only
    covers a single batch of grants. A later batch whose predecessor's unmap
    work is still pending can be unmapped up to ~106-107 ms after its expiry,
    against 103 ms for an idle stock ring. Stock has the same 101-108 jiffy
    period right after a request wakes it.
  * Purges can be 100 jiffies apart instead of stock's 101 (`time_after_eq()`
    against `time_after()`). That means about 1 % more grant-tree walks on a
    ring that never sleeps at HZ=1000, and 10 % at HZ=100.
* **Optional polish, not taken (left to the maintainers)**, so that the reviewed
  and tested code stays exactly as it is:
  * Gemini: read `pgrant_timeout` once per check. `persistent_gnt_timeout()` and
    the expiry computation read it twice. If root writes 0 in between, one scan
    treats an unused grant as expired and unmaps it. This is harmless, and stock
    also reads it twice in the source.
  * Gemini: on 64-bit, use `MAX_SCHEDULE_TIMEOUT` for the "nothing can expire"
    sleep, to avoid arming a timer on every idle sleep
    (`BITS_PER_LONG < 64 ? MAX_JIFFY_OFFSET : MAX_SCHEDULE_TIMEOUT`).
  * Fable: split v3 into three patches: publish-after-init, the timeout helper
    (it changes the meaning of timeouts above 49.7 days, which wrapped in
    stock), and the idle sleep. Also `smp_store_mb()` on the thread side.
* **Freezer fix tested in the lab** (the test Fable's round-3 review asked
  for): stock fails to freeze, the patched module freezes and the ring stays
  halted after the thaw (§1.9).

### Round 3 (2026-12-08), after the round-2 reviews of v2

Reviews of v2:
* `notes/verify-platform-fable-r2.md` (Fable): no blocking defect, ready for an
  RFC after small fixes. It also ran a hostile userspace frontend in the lab;
  every case passed.
* `notes/verify-platform-gemini-r2.md` (Gemini): conditional ship.

**blkback v3:** `patches/platform-linux-xen-blkback-idle-wakeups-v3.patch`
(commit `e0c6a95`, tag `blkback-idle-v3`); v2 stays tagged `blkback-idle-v2`.
The v2 -> v3 diff only touches `blkback.c` (+42/-25 lines):

| # | Item | Diff |
|---|---|---|
| 1 | Missing barrier: a kick could be lost | `smp_mb()` right after `WRITE_ONCE(ring->kicked, false)`, as for `waiting_reqs`, **and** `smp_mb()` in `xen_blkif_ring_kick()` before the flag is set. The kernel memory model needs both: this is its "R" pattern (`tools/memory-model/litmus-tests/R+fencembonceonces.litmus`: "weakening either of the barriers would cause the resulting test to be allowed"). On x86, which keeps stores in order, the first barrier alone is enough; the second one matters for arm64 dom0s. |
| 2 | No expiry when grants never expire | `purge_persistent_gnt()` only sets `pgnt_expires_valid` when `persistent_grant_unused_seconds` is not 0. That setting no longer costs an extra grant-tree walk per request burst. |
| 3 | Purge at most every 100 ms, as stock | `xen_blkif_pgnt_expired()` is removed; the purge condition is again only `time_after_eq(jiffies, next_lru)`. The idle sleep now targets the later of the oldest grant's expiry and `next_lru`. *Round 4:* purges are at least 100 jiffies apart, against 101 in stock (`time_after()`). |
| 4 | Gemini's polish | New `pgrant_timeout_jiffies()` = `min_t(u64, (u64)secs * HZ, MAX_JIFFY_OFFSET)`, used by `persistent_gnt_timeout()` and by the expiry computation. `secs_to_jiffies()` itself multiplies in the argument's type (32 bits) and would wrap like `HZ * pgrant_timeout`. Plus `READ_ONCE(vbd->size)` at the loop top. |
| 5 | Wording | The commit message and this report now say "unmapped within one 100 ms interval of expiry, as before" instead of "at once" (*round 4:* "plus the same timer rounding, up to ~8 ms, as stock"), and list the two bounded extra-work cases. §1.4 item 4 now names all the contexts disconnect runs in. |
| 6 | Pre-existing freezer finding | Recorded separately in §1.9, with a separate one-line patch proposal. It is not part of v3. |
| 7 | **New, found while preparing v3:** on 32-bit kernels the purge could stop for weeks | v1, v2 and v3-rc1 slept with `MAX_SCHEDULE_TIMEOUT` when nothing could expire. On a 32-bit kernel, after more than 2^31 jiffies of idleness (24.8 days at HZ=1000), `time_after_eq(jiffies, next_lru)` is false, so after the I/O resumed the purge would not run for up to 24.8 more days. v3 sleeps at most `MAX_JIFFY_OFFSET` (12.4 days on 32-bit), and each such timeout runs the purge check. **Model only** (`platform/scripts/jiffies32-model.py`, output in `platform/evidence/jiffies32-model-output.txt`), first purge after the I/O resumes, for idle times of 0-120 days: v3-rc1 up to 24.8 days late in 398 of 966 cases; v3 and stock at most 0.1 s. Cost on 64-bit: the idle wait now arms a timer, which the timer wheel fires after about 12 days; the thread then goes back to sleep without running its loop. Nothing was run on a 32-bit kernel. |

The first live re-test ran before the second barrier (item 1) and item 7 were
added. That build is kept as tag `blkback-idle-v3-rc1` (commit `a1e019b`,
module sha256 `7232e4ac...`).

**Checks:**
* Built against kernel-devel-6.18.64 with the kernel's own compiler (gcc 14.3.1
  Red Hat), `W=1 KCFLAGS=-Werror`: 0 warnings for the unmodified, v3-rc1, v3
  and stock-plus-freezer-fix sources (`platform/evidence/v3-build-checkpatch.txt`).
* `git apply --check` passes for v3 and for the freezer fix on v7.3.7 and
  mainline (`platform/evidence/v3-apply-check.txt`).
* Live re-test of the final v3 in two throwaway qubes (§1.6), once, after the
  lab VM came back from an out-of-memory restart: 0 idle wake-ups, 224 MiB of
  checksummed I/O, unused grants unmapped within 40 ms of stock's own times,
  the parameter kick works, clean unload and kernel logs. v3-rc1 gave the same
  results in an earlier run.

### Round 2 (2026-12-08), after the Fable and Gemini reviews

Reviews: `notes/verify-platform-fable.md` (anthropic/claude-fable-5-2; it also ran
the two-qube test of the v1 blkback patch) and `notes/verify-platform-gemini.md`
(google/gemini-4-carbon; source and objdump review). Their corrections are folded
in below.

* **blkback patch v2**: `patches/platform-linux-xen-blkback-idle-wakeups-v2.patch`
  (commit `fd910e3`, tag `blkback-idle-v2` in `platform/kpatch`). v1 stays as
  `patches/platform-linux-xen-blkback-idle-wakeups.patch` (tag `blkback-idle-v1`)
  for reference only; do not use it.
  * **Crash window fixed** (Fable defect A, Gemini bug 1). v1 could make a dom0
    kworker dereference NULL. `xen_blkif_alloc_rings()` published the ring array
    before it initialised the rings' wait queues, and the new size poll could
    `wake_up()` such a zero-filled wait queue. v2 initialises all rings before
    publishing them under `rings_lock`.
  * **Grants unmapped late fixed** (Fable defect B). v1 was measured at 62.2 s
    instead of 60.1 s. Timer-wheel timeouts fire up to 1/8 late, so v2 sleeps at
    most 7/8 of the remaining time and unmaps as soon as the expiry is reached.
    Measured live: no later than stock (§1.6). *Round 3 correction:* that
    precision held only for the oldest batch of grants, and v2 could purge more
    often than every 100 ms. v3 keeps the stock purge limit. The correct
    statement is "within one 100 ms interval of expiry, plus the same timer
    rounding (up to ~8 ms) as stock".
  * **Negative timeout fixed** (Gemini bug 2). v1 read `jiffies` twice when it
    computed the sleep time. A tick in between could pass a negative timeout to
    `schedule_timeout()`, which prints an error and a stack dump. v2 reads
    `jiffies` once.
  * **Resize no longer depends on ring 0 alone** (Fable C). The size poll now
    wakes every ring of a resized disk, as every ring used to check the size.
  * **Module parameter changes take effect at once again** (Fable D). Writing
    `max_buffer_pages`, `max_persistent_grants`, `persistent_grant_unused_seconds`
    or `log_stats` wakes all rings. Measured: after lowering the grant timeout
    to 10 s, the unmap work ran 9.8 s after the last frontend event (§1.6;
    grants of the earlier requests had expired slightly earlier).
  * **Smaller fixes:**
    * The unmap check uses `time_after_eq()` and also runs when the expiry is
      reached (Gemini bug 3). *Round 3:* the "also runs when the expiry is
      reached" part was removed again; the purge runs at most once per 100 ms,
      as in stock (at least 100 jiffies apart, against 101 in stock).
    * `vbd->size` and `buffer_squeeze_end` use `READ_ONCE()`/`WRITE_ONCE()`
      where they are shared (Gemini 4).
    * `reclaim_memory()` also checks `be->blkif`. This is defensive only:
      `xenbus_dev_probe()` and `xenbus_dev_remove()` already hold `reclaim_sem`
      (`xenbus_probe.c:306-308, 351-353`), which the shrinker only try-locks.
  * **Kept on purpose** (Fable E): one shared size check every 100 ms.
    Qubes' `qubes.ResizeDisk` may only read cached data after `lvextend`, so it
    relies on the backend noticing the new size on its own. The commit message
    now says so. A slower or deferrable check would first need a change to
    `qubes.ResizeDisk`.
  * Re-tested live in two throwaway qubes (§1.6). Compiled with the kernel's own
    compiler (`W=1 -Werror`, 0 warnings). `git apply --check` passes on v7.3.7
    and mainline.
* **KFENCE (§3)**:
  * Corrected the saving: in the lab, KFENCE ran 9.60/s before and 6.24/s after
    on an otherwise unchanged idle qube. That means 35 % fewer sampling chances
    while idle; the full 10/s is only saved once the other 10 Hz timers are gone.
  * Now presented as a trade-off for the kernel maintainers to decide:
    Kicksecure's `security-misc` treats KFENCE as hardening.
* **Stubdomain (§4)**:
  * The round-1 patch targets `main` only (R4.4, QEMU 11.1.3).
  * Added a release4.3 variant (QEMU 9.0.2, `update_displaychangelistener()`).
  * Both pass a syntax-level compile check against the matching QEMU headers.
    Neither was built into a stubdomain.
* **Compaction (§5)**: moved to "not recommended without real-hardware data".
  Round 1 misread two vmstat counters.
* **CAL (§2)**: Fable measured the cause directly in the lab: 62 % of dom0's idle
  CAL interrupts woke a blkback ring thread.

## Ranked findings

| # | Finding | Evidence tier | Typical desktop impact | Fix |
|---|---|---|---|---|
| 1 | Every xen-blkback ring thread wakes ~10 times/s while idle | Source (exact tag); lab dom0 (56-80 rings, 9.6/s each); two-qube tests in throwaway qubes (lab, a qube as backend): v3 0 idle wake-ups vs 9.6/s per ring, 224 MiB verified I/O, grants unmapped within ~100 ms of expiry as stock, parameter wake-up OK (§1.6); v2 also passed resize, memory-pressure, freezer, unload and Fable's hostile-frontend runs; built with the kernel's own compiler | ~70-80 rings on a typical desktop: ~700 wake-ups/s in dom0, each a timer expiry and often a wake-up IPI | `patches/platform-linux-xen-blkback-series-v3-2of2-idle-wakeups.patch` (v3, patch 2/2 after the freezer fix; dom0 kernel; conditions before shipping in §1.8); stop-gap: fewer queues |
| 2 | dom0 "CAL" IPIs (~455-557/s at idle) are wake-up IPIs; ~60 % wake blkback ring threads | Source; lab (Fable's ftrace attribution: 1522 of 2455 CAL in 5 s) | Falls with #1 | None beyond #1 |
| 3 | KFENCE re-arms a non-deferrable 100 ms timer in every Qubes kernel | Real hardware (9.6 runs/s in this qube); lab A/B | Up to 10 timer wake-ups/s per running kernel. Lab, idle qube, `kfence.deferrable=1`: KFENCE 9.6 -> 6.2 runs/s, timer interrupts 82 -> 65/s | Maintainer trade-off (it also samples less): boot option `kfence.deferrable=1` (preferred, easy to revert) or `CONFIG_KFENCE_DEFERRABLE=y` |
| 4 | Stubdomain QEMU refreshes the emulated VGA every 30 ms with no viewer (sys-net, sys-usb by default) | Source; syntax-level compile check of both patch variants; lab CPU-time A/B by Fable (the display is about 90 % of an idle stubdomain's CPU time); the wake-up rate itself cannot be measured in the lab | ~33 stubdomain wake-ups/s per HVM qube (from source) | `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch` (main, R4.4) and `...-idle-refresh-release4.3.patch` (R4.3) |

Not recommended without real-hardware data: `vm.compaction_proactiveness = 0`
in dom0 (§5).

Not ranked as findings, but noted: `meminfo-writer` polls `/proc/meminfo` 10 times/s in dom0
and in every qube (lab: 9.9-10.1 wakeups/s per instance). That belongs to the memory-balancing
area (qubes-linux-utils) and is left to that reviewer.

---

## 1. xen-blkback: every ring thread wakes up 10 times per second while idle

### 1.1 What the code does

`drivers/block/xen-blkback/blkback.c` at `v6.18.64`:

* `:120` `#define LRU_INTERVAL 100` (ms).
* `xen_blkif_schedule()` `:554-631` is the per-ring kernel thread (one per ring,
  named `<frontend domid>.xvd<x>-<ring>`; created in `xenbus.c:111`). Each loop
  iteration:
  * `:568` checks whether the backing device was resized (`vbd->size != vbd_sz(vbd)`).
  * `:571-578` waits for a request with `wait_event_interruptible_timeout(...,
    msecs_to_jiffies(LRU_INTERVAL))`; on timeout it jumps to `purge_gnt_list`.
  * `:604-617` runs `purge_persistent_gnt()` (`:332-409`, a walk over the whole
    persistent-grant rbtree, up to 1056 nodes) and trims the free page pool to
    `max_buffer_pages`.
* The only reasons for the timeout are: purge persistent grants that were unused
  for `persistent_grant_unused_seconds` (60 s), trim the free page pool, honour
  `buffer_squeeze_end` (set by `reclaim_memory()`, `xenbus.c:886-894`), print
  `log_stats`, and notice a resize of the backing device.

So an idle ring wakes up every 100 ms (9.6/s measured: timer-wheel rounding),
walks its grant tree and goes back to sleep, even when it has no persistent
grants and an empty page pool.

How many rings: one per (virtual disk x queue). A Linux qube has 4 disks
(xvda root, xvdb private, xvdc volatile, xvdd kernel modules). The number of
queues is `min(frontend vCPUs, xen_blkfront.max_queues = 4
(xen-blkfront.c:143), backend max_queues = dom0 online CPUs)`. Qubes default
`vcpus` is 2 (`qubes/vm/qubesvm.py:882-889`). An HVM qube additionally has a
stubdomain with the same 4 disks and 1 vCPU (4 more rings).

| Qube (defaults) | Rings in dom0 |
|---|---|
| PVH qube, 2 vCPUs | 4 x 2 = 8 |
| HVM qube (sys-net, sys-usb), 2 vCPUs | 8 + 4 (stubdomain) = 12 |
| qube with 4 or more vCPUs | 4 x 4 = 16 |
| Typical desktop: sys-net, sys-usb, sys-firewall, sys-whonix, 4 app/disposable qubes | 12+12+8+8+4x8 = 72 rings, about 690 wakeups/s |

Real hardware (this qube): `/sys/block/xvd{a,b,c,d}/mq` has 4 queues each and
`dmesg` shows `persistent grants: enabled` for all 4 disks, so this one qube
alone accounts for 16 ring threads, about 154 wakeups/s, in the user's real
dom0 (inferred from the frontend side: the real dom0 is not observable from here).

### 1.2 Live lab measurement (dom0, read-only /proc)

Script: `platform/scripts/kthr-sample.py` (reads `/proc/*/task/*/status`,
`/proc/interrupts`, `/proc/softirqs`). Raw output:
`platform/evidence/dom0-sample1.txt`.

* 30 s sample with 9 running domains: **56** ring threads, every one at
  **9.59-9.69 voluntary wakeups/s** (one at 13.85/s had real I/O). Sum about
  **538 wakeups/s, 74 % of all 725.5 voluntary context switches/s in dom0**.
* Later 30 s sample with more qubes running (other reviewers' throwaway qubes):
  **80 ring threads, 774.7 wakeups/s**; `/proc/<pid>/schedstat` shows
  **9.66 µs on-CPU per wakeup** plus 7.15 µs runqueue wait (nested-lab
  numbers, inflated; this excludes the timer interrupt, the IPI and Xen's own
  vCPU block/unblock).
* At the same time dom0 took ~1000 timer interrupts/s (74-116 per vCPU) and
  557 "CAL" IPIs/s (see finding 2).

### 1.3 Why it matters on a desktop

Each wakeup is a timer expiry and often a cross-CPU wakeup IPI (finding 2)
in dom0, which is a PV guest: every one goes through Xen (singleshot timer
hypercall, event channel upcall, `SCHEDOP_block` when idle again). Hundreds of
these per second keep physical CPUs from staying in deep C-states and cost
battery on laptops, for no work at all. Lab CPU numbers are inflated by nested
virtualisation, so no wattage or CPU% claim is made for real hardware.

### 1.4 Proposed fix (kernel patch, v3)

`patches/platform-linux-xen-blkback-idle-wakeups-v3.patch` (against `v6.18.64`;
`git apply --check` also passes on `v7.3.7` and mainline `v7.4-rc6` with small
offsets, `platform/evidence/v3-apply-check.txt`; dry run only). The changes from
v1 and v2 are listed in the changelog. What v3 does:

1. **How long an idle ring may sleep** (`xen_blkif_sleep_time()`, which reads
   `jiffies` once):
   * While the ring is busy, keep the 100 ms timeout as before. Busy means:
     requests in flight, unmap work pending, page pool above
     `max_buffer_pages`, memory-pressure window open, grant tree over
     `max_persistent_grants` or overflowed, or `log_stats` set.
   * With no persistent grants, or with `persistent_grant_unused_seconds=0`,
     sleep for as long as possible: `MAX_JIFFY_OFFSET` rather than
     `MAX_SCHEDULE_TIMEOUT`, so that on 32-bit `next_lru` never falls 2^31
     jiffies behind (changelog item 7).
   * Otherwise sleep towards the later of two times: when the oldest unused grant
     expires (recorded by `purge_persistent_gnt()` while it walks the tree anyway),
     and when the next purge is allowed (`next_lru`). Sleep at most 7/8 of the
     remaining time, then look again.
   * The purge itself keeps the stock limit of once per 100 ms. It can run
     100 jiffies after the previous one, where stock's `time_after()` needs 101:
     about 1 % more grant-tree walks on a ring that never sleeps at HZ=1000
     (10 % at HZ=100).
   * Result: unused grants are unmapped **within one 100 ms interval of their
     expiry, plus the same timer rounding (up to ~8 ms) as stock**, at the cost
     of a few wake-ups per expiry instead of 600 a minute.
   * Why 7/8: timer-wheel timeouts never fire early, and fire late by at most
     8/63 of the timeout (about 1/8; `kernel/time/timer.c`, where level 0
     rounds up by 1 jiffy). So a 7/8 sleep wakes up at most 1 jiffy after the
     target; the wheel model below agrees.
   * The grant timeout is converted with `pgrant_timeout_jiffies()`: a 64-bit
     multiplication clamped to `MAX_JIFFY_OFFSET`.
   * Standalone model of the wheel (`platform/scripts/wheel-model.py`, model tier
     only; `platform/evidence/wheel-model-output.txt`), 60 s timeout, time from
     expiry to unmap:

     | Version | Max | Mean | Wake-ups per expiry |
     |---|---|---|---|
     | stock (100 ms scan) | 103 ms | 51 ms | (600 per minute) |
     | v1 | 4.1 s (32.8 s at 600 s) | | |
     | v2 | 1 ms | | 4-5 |
     | v3 | 96 ms | 51 ms | 4-5 (5-7 at 600 s) |

     The model covers one batch of grants. A later batch whose predecessor's
     unmap work is still pending is unmapped up to ~106-107 ms after its
     expiry, against 103 ms for an idle stock ring (Fable's round-3 model).
     The thread then sleeps a plain 100 ms timeout, which the timer wheel
     rounds up by 1-8 jiffies, as in stock.
2. **Suspend**: the first wait is `wait_event_freezable_timeout()`, so a thread
   that sleeps for a long time can still be frozen.
3. **Explicit wake-ups replace the periodic one** (`xen_blkif_ring_kick()`, a flag
   plus `wake_up()`):
   * The kicker issues a full barrier before it sets the flag, and the thread
     one right after it clears the flag. So a kick that arrives while the
     thread handles the previous one is not lost (the kernel memory model's
     "R" pattern needs both barriers). A woken ring re-scans its grants within
     100 ms.
   * Memory pressure: `reclaim_memory()` wakes rings whose page pool is not empty.
   * Module parameters: writing one of the four housekeeping parameters wakes all
     rings (`module_param_cb()` + `xen_blkif_kick_all()`).
   * Online resize: one delayed work checks the size of all VBDs every 100 ms and
     wakes all rings of a VBD whose size changed. The ring threads do the resize
     as before.
   * The 100 ms resize check is kept for `qubes.ResizeDisk`, which reads through
     the page cache after `lvextend`. It costs 10 wake-ups/s for the whole
     backend.
4. **Rings are published only when ready.** `xen_blkif_alloc_rings()` initialises
   the rings before publishing them. The size poll, the parameter hook and
   `reclaim_memory()` look at rings under `rings_lock` at any time, and now
   never see a half-initialised one. No other path can see one either:
   * `connect_ring()` (which allocates) and `xen_update_blkif_status()` run in
     the xenwatch thread.
   * `xen_blkif_disconnect()` (which unpublishes and frees) runs in three
     places. Only one teardown path can run at a time (Fable's round-2 source
     check: the watches are unregistered before remove, and the deferred free
     runs after the last reference is gone):
     * in the xenwatch thread on a frontend state change;
     * from remove (unbind or `rmmod`), after the watches are unregistered and
       under `reclaim_sem`;
     * from the deferred-free worker, after the last reference is gone.
     In each case it frees the array only after unpublishing it under
     `write_lock`.
   * The ring threads and the event-channel handler start only after connect.
   * The sysfs statistics (`VBD_SHOW_ALLRING`) only read counters, which are zero
     in `kcalloc()`ed memory.
5. **Intended behaviour changes: none.**
   * Parameter writes still reach idle rings.
   * The resize latency bound is unchanged (100 ms).
   * Unused grants are unmapped within one 100 ms interval of expiry, plus the
     same timer rounding (up to ~8 ms) as stock.
   * The purge runs at most once per 100 ms (at least 100 jiffies apart; stock
     101).
   * **Two bounded cases of extra work** (found by Fable). Both need an admin to
     resize the backing device; a frontend cannot cause either on its own:
     * (a) On a resize every ring of the VBD runs `xen_vbd_resize()`: N xenstore
       transactions and N `VBD Resize` log lines instead of usually one. This
       also happens today when rings race.
     * (b) If no ring thread of the VBD can do the resize, because bogus
       requests halted them, the size poll kicks them every 100 ms until the
       frontend reconnects (Fable measured 30 kicks in 3 s). Each kick is a
       flag write, a barrier and a wake-up of an empty wait queue.

**Compile test:**
* Out-of-tree module against `kernel-devel-6.18.64-1.qubes.fc41` (RPM from
  yum.qubes-os.org, sha256 `eb62e770...`), with the kernel's own compiler
  `gcc (GCC) 14.3.1 20251022 (Red Hat 14.3.1-4)` and `W=1 KCFLAGS=-Werror`.
* Unmodified, v3-rc1 and v3 sources all build with 0 warnings
  (`platform/build/{orig,v3-rc1,v3}/build-W1.log`; v3 module sha256
  `5b2f3750...`, v3-rc1 `7232e4ac...`; `platform/evidence/v3-build-checkpatch.txt`).
* checkpatch reports only "missing Signed-off-by", the Co-authored-by trailer, and
  one style CHECK: a line ending in `(`, laid out like the stock line it
  replaces.

### 1.5 Interim mitigation without a kernel change

`xen_blkback.max_queues` (module parameter, `blkback.c:102-105`, 0644;
default `num_online_cpus()` at `:1541-1542`) caps the queues per disk for newly
connected disks, e.g. `options xen_blkback max_queues=1` in
`/etc/modprobe.d/` in dom0 (the module is loaded at boot through
qubes-vmm-xen `xen.modules-load.conf:4`), or at runtime by writing
`/sys/module/xen_blkback/parameters/max_queues` (affects disks connected
afterwards). With 1
queue a 2-vCPU qube has 4 rings instead of 8 (16 for 4-vCPU qubes), so idle
wakeups drop by 50-75 %. Trade-off: less I/O parallelism for qubes doing
heavy parallel I/O. Not measured on real hardware; offered only as a stop-gap.

### 1.6 Live tests of the patched driver (throwaway qubes, lab)

**Round 3: re-test of v3** (`platform/scripts/orchestrate-v3.sh`):
* Same setup as round 2: backend `pb-platform-1` and frontend `pb-platform-2`,
  PVH, 2 vCPUs, kernel 6.18.64-1.qubes.fc41, 64 MiB tmpfs-backed loop device,
  2 queues, persistent grants on. Each run measured stock and the patched
  module one after the other; both qubes were removed afterwards.
* **Final v3** (module sha256 `5b2f3750...`, printed in the log): one run,
  `platform/evidence/live-v3-two-qube.log`. It ran after the lab VM had been
  restarted following an out-of-memory kill on the lab host at 05:15 UTC
  (caused by another test, not by this one).
* **v3-rc1** (module `7232e4ac...`; v3 without the second barrier and the
  32-bit sleep cap): one earlier run, `platform/evidence/live-v3-rc1-two-qube.log`.

| Check | Stock 6.18.64 (final run) | v3 (final run) | v3-rc1 (earlier run) |
|---|---|---|---|
| Idle ring wake-ups, 60 s | 9.61 + 9.62/s | **0.00 + 0.00/s** (all twelve 5 s windows 0) | 0.00 + 0.00/s |
| Size-check work | - | 96 runs/10 s with one VBD; **0 runs in 5 s** after detach | same |
| Real I/O, checksummed (6 x 32 MiB O_DIRECT, then 2 parallel buffered jobs) | - | **224 MiB, ok=8 bad=0** | same |
| Wake-ups per ring in the 100 s after that I/O | not measured (9.6/s gives ~960) | **11 and 10**, all between 50 and 60 s, else 0 | 10 and 11, same windows |
| Unmap after the 8 MiB O_DIRECT reads ("burst 1"), seconds after burst 1 | 59.955 / 60.072 | **59.979 / 60.066** | 59.993 / 60.055 |
| Unmap after the 4k reads 5 s later, seconds after the last read | 60.006 / 60.021 | **60.043 / 60.049** | 60.044 / 60.061 |
| Ring wake-ups in the 80 s after the last request | 1536 | **22** | 22 |
| `persistent_grant_unused_seconds` lowered to 10 while the rings sleep with grants mapped | - | `xen_blkif_kick_all` called once; unmap work **9.859 / 10.037 / 10.068 s** after the last frontend event | once; 9.891 / 9.998 / 10.004 s |
| Unload and kernel log | - | `rmmod` OK, stock module restored; **0 problem lines** in both qubes | same |

So v3 keeps the zero idle wake-ups. It unmaps unused grants within the same
~100 ms of their expiry as stock does (in the final run between 6 ms earlier
and 37 ms later than stock's own times), and needs 22 wake-ups instead of
1536 for it. The unmap work that runs 9.86 s after the last frontend event
handles grants of earlier requests, which expired earlier. Both builds behaved
the same, as expected on x86-64: the changes between them add a barrier on a
rare path and a timer that only fires after about 12 days.

**Round 2: Fable's hostile-frontend runs of v2** (`notes/verify-platform-fable-r2.md`
§3). These ran against v2, not v3. v3 changes code they exercised (the kick,
the purge rate limit, the idle sleep), so they are evidence for v2 only. A
userspace frontend written for the test (`ufront.py`) did the following, all
PASS, with v2 behaving like stock wherever the two could be compared:
* reconnected 100 times with 1/2/1/2/4 rings (4 is over the limit and was
  refused), under 2.58 million parameter writes, 384 `drop_caches` and 134
  resizes;
* stopped reading responses mid-I/O, then died without closing: all grants were
  unmapped on time, then 0 wake-ups;
* had a dead connection taken over with a different ring count;
* had its qube killed mid-I/O, followed by a clean `rmmod`.

The same run measured the halted-ring freezer issue in §1.9.

**Round 2: v2 tests by this reviewer** (superseded by v3, kept for the record)

**Setup:**
* Backend `pb-platform-1` (PVH, 2 vCPUs, kernel 6.18.64-1.qubes.fc41) serves a
  64 MiB tmpfs-backed loop device to frontend `pb-platform-2` (`qvm-block attach`).
* 2 queues, persistent grants on. Both qubes were removed afterwards.
* Scripts: `platform/scripts/orchestrate-v2.sh` and `orchestrate-v2b.sh`, derived
  from the verifier's `verify-platform-fable/orchestrate-verify.sh` and
  `purge-timing.sh`.
* Logs: `platform/evidence/live-v2-two-qube-run1.log` and `...-run2.log`.
* Run 1's reconnect step (driver unbind/bind in the frontend) left a regular file
  `/dev/xvdi` in the frontend, which made its later freezer, detach/attach and
  I/O steps meaningless. Those steps were repeated in run 2 with new qubes. The
  backend-side results of run 1 (teardown, unload, kernel log) are valid.
* The v1 column is Fable's run of v1 (`notes/verify-platform-fable.md` §1.2).

| Check | Stock 6.18.64 | v1 (Fable's run) | v2 (this round) |
|---|---|---|---|
| Idle ring wake-ups, 60 s | 9.60 + 9.60/s | 0 + 0/s | **0.00 + 0.00/s** |
| Real I/O, checksummed: 6 x 32 MiB O_DIRECT, then 2 parallel buffered jobs | - | 224 MiB, ok=8 bad=0 | **224 MiB, ok=8 bad=0** |
| Wake-ups per ring in the 100 s after that I/O | ~960 | 2 and 4 | **12 each, all in the 55-60 s window (approach + unmap), else 0** |
| When unused grants are unmapped. Method: 8 MiB O_DIRECT read per queue ("burst 1"), one 4k read per queue 5 s later; ftrace on the unmap work | burst 1 + 60.00 / 60.10 s; 4k reads + 60.04 / 60.05 s | **burst 1 + 62.2 s** (late); 4k reads + 60.05 s | **burst 1 + 59.93 to 60.11 s** (two rounds per ring, oldest grants first); **4k reads + 59.99 / 60.00 s** |
| Ring wake-ups in the 80 s after the last request | 1536 | 8 | 24 |
| `persistent_grant_unused_seconds` lowered to 10 while rings sleep with grants mapped | - | not acted on until the next wake-up | `xen_blkif_kick_all` called once; grants unmapped **9.76 / 9.87 s** after the last request |
| Memory-pressure wake-up (`drop_caches` x2, pools not empty) | - | 2 wake-ups, none at the second | 10 `reclaim_memory` calls, **2 wake-ups (one per ring), none at the second `drop_caches`** |
| Online resize while both rings sleep (0 wake-ups in the 4 s before) | - | ring 0 woken | **both rings woken**; `VBD Resize: new size 196608` (logged by both rings); frontend sees 196608 sectors; new area written and read back OK |
| Frontend connects only after the disk was resized, 5 cycles. Driver autoprobe off, attach, resize, then probe: the rings are published while the size check is already waking them | - | - | **5/5: new size seen, read in the new last MiB OK, no warning** (this runs the publish path; a race this short cannot be proven absent by testing) |
| Size-check work | - | 96 runs/10 s; 0 without VBD | 96 runs/10 s; **0 runs in 5 s without VBD** |
| Freezer (`pm_test=freezer`), rings asleep with no timeout | rc=0 | rc=0 | **rc=0**, freezable tasks frozen in 0.000 s |
| Freezer while the frontend writes | - | rc=0, 0 errors | **rc=0, 100 writes, 0 errors**, slowest 5.23 s (the 5 s freeze) |
| 3 detach/attach cycles with verified I/O | - | OK | **OK** (detach 0.3 s) |
| Unload | `rmmod` OK | `rmmod` OK | **`rmmod` OK**, stock module reloaded |
| Kernel log of both qubes (`BUG:`, `WARNING:`, `Oops`, `Call Trace`, `schedule_timeout: wrong`, hung task) | | 0 lines | **0 lines** in both runs |

**Limits** (unchanged from the verifier's list):
* The backend was a qube kernel, not dom0.
* `pm_test=freezer` only: no real S3 with the Qubes suspend scripts.
* 2 rings and 1 VBD; no many-ring load.
* A well-behaved Linux frontend: no malformed requests, no `-EACCES` path, no
  reconnect storms.
* No memory pressure in a loaded dom0.
* Only 6.18.64 was run. 7.3.7 and mainline: `git apply --check` only.

**Round-1 note:** round 1 tried a single qube attached to itself. That setup
hangs in `blkfront_connect` with the stock module as well, so it only exercised
idle behaviour and resize. The two-qube runs above replace it.

### 1.7 Security argument

* **Invariant 1: dom0 keeps treating qube data as untrusted.**
  * The patch does not change how requests, grants or xenstore data from the
    frontend are parsed or validated. `do_block_io_op()`,
    `dispatch_rw_block_io()`, grant mapping and the persistent-grant tree are
    unchanged.
  * New state: a timestamp and two booleans in the ring structure, a list of VBDs
    kept by the backend, and parameter setters reachable only by root through
    sysfs.
  * No new grant mapping, no new xenstore node, no new privilege. One qube's
    activity never wakes another qube's rings.
* **Denial of service: nothing new.**
  * No frontend action reaches `xen_blkif_ring_kick()`. Kicks come from root
    (parameters), from an admin resize of the backing device, and from the
    kernel's shrinker.
  * The purge keeps the stock limit of one run per 100 ms.
  * The expiry schedule only adds a few wake-ups per expiring set of grants. A
    frontend that wants wake-ups gets them more cheaply by sending requests, as
    it always could.
  * Memory-pressure wake-ups only go to rings with a non-empty page pool and stop
    once the pools are empty (measured with v2, §1.6).
  * Bounded extra work: the two admin-triggered cases in §1.4 item 5.
* **Invariant 2:** grant revocation, scrubbing and IOMMU are untouched. Unused
  grants are unmapped within one 100 ms interval of expiry, plus the same
  timer rounding as stock, and the cap on persistent grants per ring is
  unchanged. Fable's round-2 run against
  v2: a frontend that stopped reading responses and then died still had all
  its grants unmapped on time.
* **Invariant 4:** online resize, the grant timeout, memory pressure, parameter
  changes, suspend freezing and unload behave as before. v2 was tested for all
  of them in qubes (§1.6, round 2). The v3 re-test covered the grant timeout, a
  parameter change and unload. Nothing was tested with dom0 as the backend.

### 1.8 Regression risk and conditions before shipping

**Risk: low to medium.**
* The reviews found no blocking defect in v2. In round 3 both reviewers found
  no defect in v3 and called it ready for an RFC.
* v3 only adds the small fixes listed in the changelog, and passed one live
  re-test.
* The publish-before-init fix is argued from source; tests only ran that path.

**Conditions before it goes into a Qubes dom0 kernel** (from both reviews; none
is met yet):
1. **dom0 as the backend**, on a private test machine:
   * normal qube start/stop and disposables;
   * HVM qubes with stubdomains, and pvgrub and stubdomain hand-overs, which
     reconnect with a different ring count;
   * `qvm-volume resize` of a running qube;
   * `qvm-block attach/detach`.
2. **Real S3 suspend and resume** with the Qubes suspend scripts, idle and under
   disk I/O. So far only `pm_test=freezer` has run, in a qube, with v2.
3. **70-80 rings** (a typical desktop), including 4-vCPU qubes (4 queues per
   disk), with a parameter write and a resize while all rings are idle.
4. **Memory pressure in a loaded dom0**: the shrinker now wakes rings.
5. **A debug kernel** (KASAN, lockdep, `CONFIG_DEBUG_ATOMIC_SLEEP`) running the
   reconnect stress. The lab kernel has only KFENCE sampling.
6. **Build and run on 7.3.x** (`kernel-latest`). Only 6.18.64 was built and run;
   `git apply --check` is not a build.
7. **Real-hardware numbers for the benefit**: wake-ups and package C-state
   residency in dom0. The lab can only count wake-ups.
8. **The freezer fix** (§1.9, patch 1/2): it passed one lab test in a qube
   (stock fails to freeze, the patched module freezes). It still needs dom0 as
   the backend and real S3, then a maintainer decision.
9. **A `Signed-off-by:`** from the person who submits it (xen-devel; maintainers
   Roger Pau Monné and Juergen Gross), or carry it in `qubes-linux-kernel`.
10. **The round-2 lab tests repeated with v3**: resize, memory-pressure kicks,
    freezer, and Fable's hostile frontend. v3 changed code they exercised; the
    round-3 re-test covered only idle, I/O, grant expiry, a parameter change
    and unload.

For an RFC cover letter (Fable, round 3), state the testing as it is:
* v3 had one lab run with a qube as the backend and a normal Linux frontend.
* The hostile-frontend, resize, memory-pressure and freezer tests of the perf
  patch ran on v2 only. The freezer fix had one run in a qube.
* There was no dom0 backend and no real suspend. Only 2 rings were used, on
  x86-64 only. arm64 and 32-bit were covered by reasoning and models only.

The submitter must also add a `Signed-off-by:` and credit tool help as described
in `Documentation/process/coding-assistants.rst` (mainline).

For upstream only (Qubes OS is x86-64 only): the second barrier and the 32-bit
sleep cap were checked against the kernel memory model's documented litmus
test and a jiffies model. Nothing ran on arm64 or on a 32-bit kernel.

Upstream status: see §10. No existing Qubes issue or upstream commit was found;
the kernel mailing list archive could not be searched from the lab host.

### 1.9 Pre-existing, separate from the perf patch: a halted ring blocks the freezer

* **What happens:** when a frontend publishes an impossible request producer
  index, blkback logs "Frontend provided bogus ring requests ... Halting ring
  processing". The ring thread then waits in
  `wait_event_interruptible(ring->shutdown_wq, kthread_should_stop())`
  (`blkback.c:595-597` in stock v6.18.64; unchanged in v2/v3, v7.3.7 and
  mainline). That wait is not freezable, although the thread called
  `set_freezable()`.
* **Measured by Fable** (`notes/verify-platform-fable-r2.md` §2): lab, a
  throwaway qube as the backend with the **stock** 6.18.64 module, a userspace
  frontend with root in the other throwaway qube, `pm_test=freezer`. The backend
  qube's freeze failed with `EBUSY` after 20 s: "Freezing remaining freezable
  tasks failed after 20.004 seconds (1 tasks refusing to freeze ...)". v2 gave
  the same result.
* **Not tested:** dom0 as the backend, and real S3 with the Qubes suspend scripts.
  Whether a qube can stop the host from suspending this way is an open question.
  **No security impact demonstrated.**
* **Proposal for the kernel maintainers**, separate from the idle-wake-up patch
  and first in the series:
  `patches/platform-linux-xen-blkback-series-v3-1of2-halted-ring-freezable.patch`
  (the same change as `patches/platform-linux-xen-blkback-halted-ring-freezable.patch`;
  commit `b9befaa`, tag `blkback-halted-ring-freezable`, cut on stock v6.18.64).
  It is one change: the wait becomes
  `wait_event_freezable(ring->shutdown_wq, kthread_should_stop())`.
  * Checked: built on stock 6.18.64 with gcc 14.3.1, `W=1 -Werror`, 0 warnings
    (module sha256 `dff1676f...`); applies to v7.3.7 and mainline without an
    offset.
  * **Tested in the lab (round 4), one run:** Fable's round-2 case again, with
    `platform/scripts/orchestrate-freezer.sh` (log
    `platform/evidence/live-freezer-two-qube.log`). Two throwaway qubes, both
    removed afterwards: the backend `pb-platform-1`, and `pb-platform-2`
    running Fable's userspace frontend (`ufront.py`) as root. The frontend
    wrote a bogus request index, then `pm_test=freezer` ran in the backend qube
    while the ring was halted:

    | | Stock 6.18.64 (control) | Stock + the patch (module `dff1676f...`) |
    |---|---|---|
    | Ring halted | yes ("Halting ring processing") | yes |
    | `echo freeze > /sys/power/state` with `pm_test=freezer` | **rc=1 (EBUSY) after 20.12 s**: "Freezing remaining freezable tasks failed after 20.000 seconds (1 tasks refusing to freeze ...)", stack in `xen_blkif_schedule` | **rc=0 after 5.51 s** (5 s of it is the test delay): "Freezing remaining freezable tasks completed (elapsed 0.001 seconds)" |
    | After the thaw | thread asleep (`S`) in `xen_blkif_schedule` | thread asleep (`S`) in `xen_blkif_schedule`; the frontend's next notify, about 30 s after the thaw, got **0 responses**: the ring stays halted |
    | Frontend disconnects, reconnects with 2 rings, verified I/O | OK | OK: `kthread_stop()` still ends the freezable wait |
    | Backend kernel log, problem lines | none | none |

  * Still not tested: dom0 as the backend, real S3 (see above), and a debug
    kernel.

---

## 2. dom0 "CAL" IPIs are remote wake-up IPIs (symptom of finding 1)

* `/proc/interrupts` in the lab dom0 (30 s, 56 rings): `CAL 556.8/s`, all of it
  from the per-CPU `xen-percpu -ipi callfuncsingleN` channels (46-67/s per
  vCPU); the multi-target `callfunc` channels and `RES` (8.9/s) are near zero.
  In a PV dom0 TLB flushes are hypercalls, not IPIs, so they are not in `CAL`.
* Source: in current kernels a wakeup of a task whose CPU is idle is queued
  on that CPU's wake list and sent as a "call function single" IPI
  (`kernel/sched/core.c:3915-3962` `ttwu_queue_cond()`: "If the wakee cpu is
  idle ... use the wakelist"; `:3844-3852` `call_function_single_prep_ipi()`
  only skips the IPI if the idle CPU is polling, which Xen guests' idle loop
  does not do). Xen counts it as `CAL` in `arch/x86/xen/smp.c:262-268`.
* So `CAL` measures cross-CPU wakeups of sleeping tasks. The blkback timeouts
  (finding 1) are the largest wakeup source in dom0 (74 % of voluntary
  context switches); a ring thread's timer often expires on another CPU
  (timer migration is on: `kernel.timer_migration=1`), which then wakes the
  thread on its own idle CPU with an IPI.
* Any wakeup of a sleeping task on an idle CPU is counted here, including the
  dm-crypt and dm-thin workers that were busy in the lab only because of the
  lab's debug logging in sys-whonix. Membarrier and other multi-target calls
  would use the `callfunc` channels, which stay near zero, and PV TLB flushes
  are hypercalls. No separate fix: `CAL` falls with finding 1 (and 3).
* **Measured directly by Fable** (lab dom0, idle, private ftrace instance, 5 s,
  `verify-platform-fable/ipi-attr.sh`):
  * 2455 CAL interrupts.
  * 2317 IPIs were sent from `ttwu_queue_wakelist` (waking a task on an idle CPU).
  * 1522 of those woke a blkback ring thread: **62 % of all CAL**.
  * Next sources: `rcu_preempt` 234, unbound kworkers 165, `qmemmand` 153,
    `xenstored` 78.
  * 65 % of ring-thread wake-ups needed an IPI.
  * The small-qube CAL comparison of round 1 (22 vs 7-8/s) is withdrawn as
    support: the two qubes differed.

## 3. KFENCE re-arms a 100 ms timer in every Qubes kernel

* **Config:**
  * `CONFIG_KFENCE=y`, `CONFIG_KFENCE_SAMPLE_INTERVAL=100`,
    `# CONFIG_KFENCE_DEFERRABLE is not set`.
  * Source: Fedora `config-base:11805-11809` in qubes-linux-kernel `stable-6.18`
    (`:12031-12035` on `main`); `config-qubes` does not override it.
  * The lab dom0 config and the VM kernel are the same.
* **Code** (`mm/kfence/core.c` v6.18.64):
  * `toggle_allocation_gate()` (`:860-877`) re-queues `kfence_timer` every
    `kfence_sample_interval` ms.
  * `:926-929` uses `INIT_DEFERRABLE_WORK` only with `kfence.deferrable=1`
    (`:108-110`, a boot-time parameter, read-only at runtime).
* **Real hardware** (this 4-vCPU qube, kernel 7.3.4-1.qubes.fc41):
  * ftrace of `workqueue_execute_start` over 20 s shows **192 runs of
    `toggle_allocation_gate`, 9.6/s**. Each run is a timer expiry plus an unbound
    kworker wake-up.
  * `/sys/module/kfence/parameters`: `sample_interval=100`, `deferrable=N`.
  * Lab dom0: same settings, KFENCE enabled (1.58 M sampled allocations, 0 bugs).
* **Lab A/B** (nested; one throwaway PVH qube, idle, three boots, 60 s samples;
  `platform/evidence/kfence-ab.txt`):

  | Boot option | KFENCE runs/s | Timer interrupts/s (whole qube) | Context switches/s |
  |---|---|---|---|
  | default (`deferrable=N`) | 9.62, 9.60, 9.57 | 80.7, 81.5, 84.5 | 73.4, 72.1, 73.4 |
  | `kfence.deferrable=1` | 6.55, 5.92 | 65.7, 64.8 | 65.4, 63.9 |

  * On its own, the option saved **3.4 KFENCE runs/s (-35 %)**: 9.60 -> 6.24/s.
  * Why not more: other periodic timers wake the CPU anyway (`meminfo-writer`
    10/s and others) and run the overdue deferrable timer, which still wakes a
    kworker. The saving reaches ~9.6/s only once those 10 Hz timers are quieter.
  * The timer-interrupt drop (17/s) is larger than KFENCE alone explains. It is 3
    against 2 samples on different boots, so the supported figure is "a few to
    10 fewer timer wake-ups/s per idle kernel".
  * No real-hardware after-fix measurement exists.
* **Security: this is a maintainer trade-off, not a free win.**
  * What KFENCE is: a sampling detector (heap out-of-bounds, use-after-free,
    invalid free) that reports to the kernel log. No Qubes isolation property
    depends on it, it is not one of the brief's protected features, and the
    option does not disable it.
  * Others treat it as hardening: Kicksecure/Whonix `security-misc` sets
    `kfence.sample_interval=100` explicitly and cites the KSPP recommendation.
  * What deferrable costs: the timer sits on one CPU and only expires when that
    CPU is awake. The idle lab qube lost about 35 % of its sampling chances.
  * Mixed load was not measured: when that vCPU sleeps while another one
    allocates, sampling pauses.
  * Upstream's help text warns of "a less predictable sample interval".
  * If Qubes adopts it, prefer the boot option (`kfence.deferrable=1`, easy to
    revert per qube) over the config change. Qubes in HVM/PVH mode that boot their
    own distribution kernel only get it through `kernelopts` or their
    distribution.
* **Related:** a different KFENCE problem with PV guests is QubesOS/qubes-issues#7935.

## 4. Stubdomain QEMU polls the emulated display 33 times per second with no viewer

* **Which qubes have the emulated display:** `qubes-core-admin`
  `templates/libvirt/xen.xml:231-247` gives every HVM qube with the default
  `video-model` a VGA device and `<graphics type="qubes">`, so QEMU in the
  stubdomain runs with `-display qubes-gui`. Lab xenstore `dm-argv` of sys-net:
  `-device VGA,vgamem_mb=16 ... -display qubes-gui,domid=0,log-level=0`. The
  template has a TODO: "only add qubes gui if gui-agent is not installed in
  HVM".
* **Versions:** R4.4 (`main` of qubes-vmm-xen-stubdom-linux) uses QEMU 11.1.3 and
  the GUI agent at `9c7c030`. Qubes OS 4.3 (`release4.3`) uses QEMU 9.0.2 and the
  GUI agent at `397b35c`. Line numbers below are for `main`; the release4.3 code
  has the same structure.
* **What the GUI agent does:**
  * It registers a display listener with a `dpy_refresh` callback and never sets
    `dcl->update_interval` (`gui-agent-qemu/qubes-gui.c:453-456, 587-594`).
  * QEMU then creates the GUI refresh timer (`ui/console.c:125-144`) and re-arms
    it every `GUI_REFRESH_INTERVAL_DEFAULT` = 30 ms (`:99-123`;
    `include/ui/console.h:39`; same in 9.0.2, `console.h:46`).
  * Each tick calls the VGA update, which scans the text/graphics buffer for
    changes.
* **Nobody uses the result:**
  * `qubesgui_pv_update()` returns at once while `!qs->init_done`
    (`:423-424`), i.e. while no GUI daemon is connected.
  * For Linux HVM qubes with their own GUI agent (sys-net, sys-usb by default),
    no GUI daemon ever connects to the stubdomain. `qvm-start-daemon` starts one
    only with `gui-emulated`, debug mode, or no `gui` feature
    (`qubesadmin/tools/qvm_start_daemon.py:778-792`).
  * The lab dom0 runs no `qubes-guid` for the stubdomain ids of sys-net and
    sys-usb.
* **Impact:**
  * About 33 stubdomain wake-ups/s per HVM qube, 66/s on a default install. This
    number comes from the source.
  * The rate cannot be measured in this lab: the stubdomain has no shell, and
    `xentrace` is not available ("Function not implemented").
  * What Fable could measure (lab, one throwaway HVM qube, idle, no viewer,
    stubdomain CPU time over 30 s windows): **17-26 ms per second with the VGA
    and `-display qubes-gui`, against 0.23-0.26 ms per second with
    `video-model=none`**. So the emulated display is about 90 % or more of an
    idle stubdomain's CPU time.
  * That A/B also removes the VGA device and was nested, so it is an upper bound
    on what the patch can save, not a test of it. The long-running sys-net and
    sys-usb stubdomains used 2.4-2.7 ms per second.
* **Fix, two variants (+9/+8 lines each):**
  * `main`, R4.4: `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch`
    (against `9c7c030`, QEMU 11.1.3, `qemu_console_listener_set_refresh()`).
  * release4.3: `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh-release4.3.patch`
    (against `397b35c`, QEMU 9.0.2, `update_displaychangelistener()`).
  * Both set the idle interval (`GUI_REFRESH_INTERVAL_IDLE`, 3 s) right after the
    listener is registered and when the viewer disconnects, and the default
    interval where `init_done = 1` is set.
  * In both QEMU versions the setter re-arms the refresh timer at once when the
    interval gets shorter (11.1.3 `ui/console.c:653-662`, 9.0.2
    `ui/console.c:728-737`), so a connecting viewer gets live updates
    immediately.
  * The round-1 patch does not apply to release4.3, and its QEMU function does
    not exist in QEMU 9.0.2 (Gemini).
* **Compile check, syntax level only** (`platform/evidence/stubgui-syntax-check.txt`,
  method in `platform/scripts/stubgui-syntax-check.md`):
  * Each file was compiled with gcc 13 `-fsyntax-only -Wall -Wextra -Werror`
    against the real QEMU headers of its version, with the Qubes
    `0004-QubesGUI-display-options` qapi/ui changes applied and the qapi headers
    generated. Only `config-host.h` is a minimal stand-in.
  * Unpatched and patched files compile without diagnostics for both branches.
  * Swapping the API name makes each one fail with "implicit declaration", so
    the check does see the API.
  * Neither variant was built into a stubdomain image or run. A real build plus a
    test with an emulated-GUI (e.g. Windows) HVM qube is still needed before
    proposing it.
* **Security:** the change is inside the stubdomain's own display code. dom0's
  GUI daemon and its validation are untouched; no new channel, no new mapping.
  The emulated display still works as soon as a viewer connects.
* **Risk:** low. If some path showed the display without going through
  `qubesgui_init_connection()`, it would refresh every 3 s instead of 30 ms; none
  was found (also checked by Fable and Gemini).
* **Optional polish** suggested by Gemini, not included: refresh the surface once
  before the first window dump on connect.
* **Checked and fine in the same area: the emulated USB tablet.**
  * Qubes patch `1006-libxl-use-EHCI-for-providing-tablet-USB-device.patch`
    (qubes-vmm-xen) switched it to EHCI so that Linux guests autosuspend it.
  * In the lab sys-net, the QEMU tablet and the EHCI root hub are
    `runtime_status=suspended` (205,323 s suspended vs 5.3 s active since boot),
    so QEMU's 1 kHz USB frame timer is not running.

## 5. Not recommended without real-hardware data: proactive compaction in PV dom0

* **The observation stands:**
  * dom0 is a PV guest and cannot use transparent huge pages:
    `/sys/kernel/mm/transparent_hugepage` does not exist and `thp_fault_alloc` is
    0 in the lab dom0.
  * Yet `vm.compaction_proactiveness` is 20 (the default), so `kcompactd0` wakes
    every 500 ms: 1.96-2.0 wake-ups/s (`mm/compaction.c:33`, `kcompactd()`
    `:3174-3194`).
* **Correction (Gemini): round 1 misread the counters.**
  * `compact_daemon_wake` (568) counts only on-demand `kcompactd` runs
    (`kcompactd_do_work()`, `:3085`), which high-order allocations trigger. It
    does not count proactive ticks.
  * `compact_daemon_migrate_scanned` mixes on-demand and proactive scans.
  * So the lab dom0 does see high-order allocation pressure: `compact_stall` 922
    times in 59 h. Most proactive ticks only check the fragmentation score and go
    back to sleep.
* **Why not recommend it:** a real dom0 drives the GPU and Xorg. TTM buffer pools
  try orders 9..1 and fall back to single pages, and drivers and slabs need order
  1-3 pages. Background compaction may help there.
* **Verdict:** the gain is 2 cheap wake-ups/s. The risk was not measured on real
  hardware. Do not ship it without long-uptime GPU/Xorg measurements on real
  hardware. If ever shipped, make it conditional on PV (THP directory absent).

## 6. Checked, no problem found

| Item | What was checked | Result |
|---|---|---|
| xen-netback | `rx.c:547-590` (rx thread sleeps with `MAX_SCHEDULE_TIMEOUT` when the queue is empty), `netback.c:1602-1612` (dealloc thread: no timeout), credit timer `interface.c:567`/`netback.c:815-831` only with a rate limit | No idle timers. Lab: `vif3.0-q0-*` threads 0.03-0.07 wakeups/s |
| xen-balloon | `balloon.c:508-560`: 3600 s timeout when done, 1 s/backoff only while a target cannot be reached | Lab dom0: `xen-balloon` 0.73 wakeups/s, driven by qmemman target changes (memory-balancing area) |
| gntdev, gntalloc, evtchn | no timers; `grant-table.c:546,576` deferred-free timer and `:1331` unmap retry only when something is pending; `events_base.c:614-621` late-EOI delay only for spurious events | Fine |
| xen-pciback | only `pci_stub.c:787` (AER handling, 300 s) | Fine |
| xenbus / xenwatch | event driven | Lab dom0: 2.33 and 1.46 wakeups/s, following xenstore traffic |
| xen-blkfront (qubes) | one global delayed work every 10 s to revoke persistent grants (`xen-blkfront.c:2560-2584`) | 0.1/s per qube; real hardware: 2 runs in 20 s. Note: this is the same "one work for all devices" pattern the blkback patch uses for resize |
| Xen cpufreq | Qubes enables HWP by default (`1016-cpufreq-enable-HWP-by-default.patch`); the ondemand sampling timer is stopped on idle (`cpufreq_ondemand.c:372-382`, called from `acpi/cpu_idle.c:752` and `cpu/mwait-idle.c:1091`) | No idle wakeups from cpufreq. Lab cannot show P/C-states (nested: `xenpm` reports no cpufreq, C1 only) |
| Xen credit2 | lab `xl sched-credit2`: ratelimit 1000 µs (default); cap replenishment timer only with caps, Qubes sets none | Fine |
| dom0 vCPUs | not limited or pinned (10 vCPUs on 10 cores, `all / all`) | No change proposed: blkback, dm-crypt and dm-thin work scales with it |
| libvirt template, timekeeping | PV/PVH: `<timer name="tsc" mode="native"/>` (`xen.xml:105-108`) and `invtsc` required (`:32`); VM cmdline `clocksource=tsc` (`kernel.spec.in:532`) | Cheap TSC timekeeping. Real hardware and lab both report `current_clocksource=tsc` |
| VM kernel config | HZ=1000, `CONFIG_NO_HZ_FULL=y` (no `nohz_full=` on the cmdline, so it behaves as idle-NOHZ), full preemption set on purpose in `config-qubes:150-160` | No idle waste found; HZ only matters while CPUs are busy. Not changing it without a real-hardware benchmark |
| I/O scheduler | real hardware: `xvda`/`xvdb` scheduler `[none]`, `rotational=0`, 4 hardware queues | Right choice for a paravirtual multi-queue disk |
| LVM thin pool (installer) | lab: 64 KiB chunks, zeroing on, discards passdown (`lvs`, `dmsetup table`) | Keep. Zeroing new chunks stops a qube from reading another qube's old data from reused blocks: a security property, not waste |
| dm-crypt (dom0) | lab: `aes-xts-plain64`, `allow_discards`, no `no_read_workqueue`/`no_write_workqueue` | The two workqueue flags are security-neutral (same cipher and key, only where encryption runs). Benefit and regressions are hardware-dependent; not recommended without a real-hardware benchmark. At idle on a real desktop there is little I/O, so no idle gain is expected (the lab's kcryptd activity comes from the lab-only debug logging in sys-whonix) |
| Qube mounts | real hardware: `/` `noatime,discard`, `/rw` `relatime,discard`; dom0 `/` `discard` plus weekly `fstrim.timer` | Online discard keeps the thin pool from silently filling up. Trade-off kept |

## 7. Lab caveats and corrections

* Lab Xen command line deviates from the Qubes default
  (`/etc/default/grub` in the lab): `console=vga,com1 com1=115200,8n1
  loglvl=all guest_loglvl=all spec-ctrl=no noreboot sync_console`.
  `sync_console` makes all Xen console output synchronous and is a debug
  option. The rest of the line (`dom0_mem=min:1024M dom0_mem=max:4096M
  ucode=scan smt=off gnttab_max_frames=2048 gnttab_max_maptrack_frames=4096`)
  has no debug or performance-relevant option.
* Correction to the brief: `xen_scrub_pages=0` and `clocksource=tsc` in qube
  command lines are **Qubes defaults**, written by the VM kernel package into
  `default-kernelopts-common.txt` (`kernel.spec.in:528-541`). Scrubbing is
  only off during early boot: the Qubes initramfs turns it back on
  (`qubes-linux-utils/dracut/simple/init.sh:9-11`); the real-hardware qube
  shows `scrub_pages = 1` at runtime. The real-hardware qube's
  `/proc/cmdline` has both. `swiotlb=2048` is also the Qubes default
  `kernelopts` (`qubes/config.py:71`). Only the journald console forwarding
  and `sysctl.vm.mem_profiling=1` in the lab's per-qube `kernelopts` are lab
  deviations.
* dom0 in the lab is the backend of a `vif3.0` (dom0 serves a network
  interface to sys-net); that is a lab setup, not a Qubes default.
* The shared lab was repeatedly saturated during this review: with several
  reviewers' throwaway qubes booting, every domain showed ~100 % CPU in
  `xentop`, the L0 qemu process used 1000 % (all 10 L1 vCPUs), qube consoles
  logged `hrtimer: interrupt took 28132468 ns` and `sched: DL replenish lagged
  too much`, a fresh qube needed 76-888 s of kernel time before its first
  console line, and single qrexec calls took 3-10 minutes. Wakeup counts in
  this report are robust to that (a sleeping thread with a 100 ms timeout
  wakes about 10 times/s regardless of load); CPU times are not.

* Incidental observation (no security impact demonstrated, not investigated
  further): `qvm-block attach VM VM:loop0` (a qube's own exported device
  attached to itself) is accepted by qubesd (no check in
  `qubes/ext/block.py:501-580`). The qube's `xenwatch` thread then blocks
  for good in the partition scan, its qrexec calls time out, and the later
  `qvm-block detach` fails with `libxenlight failed to detach disk`. Seen
  twice (stock module in a PVH qube, patched module in an HVM qube). Only the
  qube itself is affected and only by a dom0 user action.

## 8. Adversarial review status

Six reviews have been done, each counted once:

| Round | Reviewer | What it covered | Verdict | Report |
|---|---|---|---|---|
| 1 | anthropic/claude-fable-5-2 | Round-1 report; ran the two-qube test of v1 | Defects A and B found, corrections C-F, compaction downgraded | `notes/verify-platform-fable.md` |
| 1 | google/gemini-4-carbon | Round-1 report; source and objdump only | Same crash window, double `jiffies` read, release4.3 stubdomain mismatch, compaction downgraded | `notes/verify-platform-gemini.md` |
| 2 | anthropic/claude-fable-5-2 | v2; ran a hostile userspace frontend in the lab | No blocking defect. "No-ship to users; RFC after small fixes" | `notes/verify-platform-fable-r2.md` |
| 2 | google/gemini-4-carbon | v2; source, objdump, wheel arithmetic | "Conditional ship": test in dom0 and real S3, Signed-off-by, 32-bit polish | `notes/verify-platform-gemini-r2.md` |
| 3 | anthropic/claude-fable-5-2 | v3 and the freezer fix; source, models, and their own reading of the live run | No defect. "Ready to send as an RFC"; wording corrections (applied in round 4); freezer fix: "hold until tested" (now tested, §1.9) | `notes/verify-platform-fable-r3.md` |
| 3 | google/gemini-4-carbon | v3; source and objdump | Ready for an RFC; optional polish (not taken, listed in the round-4 changelog) | `notes/verify-platform-gemini-r3.md` |

Every defect and correction from these six reviews is addressed in v2, v3 or
the round-4 wording (see the changelog). Two exceptions are deliberate:
* Fable's optional "do the resize in one ring only" is not done. The duplicate
  work is listed as bounded instead.
* The freezer side finding is kept separate (§1.9).

Round 4 changed no code: wording, the series order and the freezer test
only. The optional polish the round-3 reviewers listed is left to the
maintainers (round-4 changelog).

## 9. Files

All paths are relative to `aws:/srv/qubes-lab/runs/perf-broad-20261208/`.

* **Report:** `notes/platform.md` (this file).
* **Patches** (git format-patch; commits on branch `fix/security-hardening` of
  small import repos `platform/kpatch`, `platform/stubgui`, `platform/stubgui-r43`):
  * **Current: a 2-patch series, in this order** (against Linux v6.18.64):
    * 1/2 `patches/platform-linux-xen-blkback-series-v3-1of2-halted-ring-freezable.patch`:
      commit `b9befaa`, tag `blkback-halted-ring-freezable`; the same change as
      `patches/platform-linux-xen-blkback-halted-ring-freezable.patch`. Tested
      once in the lab (§1.9).
    * 2/2 `patches/platform-linux-xen-blkback-series-v3-2of2-idle-wakeups.patch`:
      commit `2da5439`, tag `blkback-series-v3`: v3 with the round-4 commit
      message.
  * `patches/platform-linux-xen-blkback-idle-wakeups-v3.patch`: v3 as reviewed
    in round 3 (commit `e0c6a95`, tag `blkback-idle-v3`; same code as 2/2, older
    commit message). Other tags: `blkback-idle-v3-rc1` (`a1e019b`, the build of
    the first live re-test) and `blkback-halted-ring-freezable-on-v3`
    (`0bf1c42`, the freezer fix cut on top of v3).
  * `patches/platform-linux-xen-blkback-idle-wakeups-v2.patch` (tag
    `blkback-idle-v2`) and `...-idle-wakeups.patch` (v1, tag `blkback-idle-v1`):
    superseded, kept for reference only.
  * `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch`: main
    (R4.4), against `9c7c030`.
  * `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh-release4.3.patch`:
    release4.3, against `397b35c`.
* **Builds:** `platform/build/{orig,v3,freezable-on-stock,series-v3}/`
  (`build-W1.log`, `xen-blkback.ko`; v3 sha256 `5b2f3750...`, freezable-on-stock
  `dff1676f...`, series-v3 (v3 plus the freezer fix) `771be457...`).
  Older builds: `platform/build/v3-rc1/` (`7232e4ac...`), `platform/build/v2/`
  (`9790033a...`) and `platform/build/patched/` (v1, `9fd66a4e...`).
* **Scripts:** `platform/scripts/`:
  * `orchestrate-v3.sh`: round-3 re-test.
  * `orchestrate-freezer.sh`: round-4 test of the freezer fix (stock control
    and patched).
  * `orchestrate-v2.sh`, `orchestrate-v2b.sh`: round-2 two-qube tests.
  * `wheel-model.py`: timer-wheel model of stock, v1, v2 and v3.
  * `jiffies32-model.py`: 32-bit jiffies model of the purge check (round 3,
    item 7).
  * `kthr-sample.py`, `thr-series.py`, `schedstat-sample.py`, `kfence-measure.sh`:
    measurement helpers.
  * `job*.sh`, `drive*.sh`, `orchestrate-selfattach.sh`: round-1 single-qube
    runs.
  * `orchestrate-2qube.sh`: round-1 two-qube script, used by Fable.
  * `stubgui-syntax-check.md`: how the stubdomain patches were syntax-checked.
* **Evidence:** `platform/evidence/`:
  * `live-v3-two-qube.log` (final v3), `live-v3-rc1-two-qube.log` (v3-rc1);
  * `live-freezer-two-qube.log` (round 4, freezer fix and stock control);
  * `live-v2-two-qube-run1.log`, `live-v2-two-qube-run2.log`;
  * `live-blkback-ab.txt` (round 1);
  * `dom0-sample1.txt`, `kfence-ab.txt`, `realhw-workqueue-20s.txt`;
  * `wheel-model-output.txt`, `jiffies32-model-output.txt`,
    `v3-build-checkpatch.txt`, `v3-apply-check.txt`, `series-v3-apply-check.txt`,
    `v2-apply-check.txt`,
    `stubgui-syntax-check.txt`.
* **Verifier material:** `verify-platform-fable/`, `verify-platform-fable-r2/`.
* **Sources used for line numbers:** `platform/src/` (exact upstream files,
  including `r43/` for release4.3).

## 10. Upstream status searched

* QubesOS/qubes-issues (GitHub search API): nothing on blkback idle wakeups,
  stubdomain display refresh or compaction; KFENCE only in #7935 (a different
  PV problem); #7404 is an unrelated compute-performance issue.
* Linux history of `drivers/block/xen-blkback/blkback.c` (GitHub API, last 40
  commits): the 100 ms loop dates back to the original persistent-grant LRU;
  later work added the unused-grant timeout ("xen/blkback: don't keep
  persistent grants too long", 2018) and the memory-pressure squeeze (2020).
  No commit removes the idle wakeup. lore.kernel.org could not be searched
  from the lab host (bot check page), so a mailing-list proposal cannot be
  ruled out.
