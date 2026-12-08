# Adversarial verification of `notes/platform.md` (hypervisor, kernels, storage, backend drivers)

Verifier: anthropic/claude-fable-5-2 (subagent, tag `fable`). Date: 2026-12-08, 02:40-03:25 UTC.
Report under review: `notes/platform.md`; patches `patches/platform-linux-xen-blkback-idle-wakeups.patch`
(commit `8592349`) and `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch` (commit `90eaf07`).

All paths below are relative to `aws:/srv/qubes-lab/runs/perf-broad-20261208/`. My scripts and raw logs are
in `verify-platform-fable/`.

## What I did

* Read both patches line by line against the exact sources (`platform/src/blkback-v6.18.64-*.c`,
  QEMU 11.1.3 `ui/console.c`, the stubdom GUI agent at `9c7c030`), plus single files fetched for the same tag
  `v6.18.64` (`kernel/freezer.c`, `include/linux/wait.h`, `kernel/time/timer.c`,
  `drivers/xen/xenbus/xenbus_probe_backend.c`, `lib/Kconfig.kfence`) into `verify-platform-fable/src/`.
* Checked that the patch applied to `platform/build/orig/*` gives byte-identical files to
  `platform/build/patched/*` (it does), and that the tested module is that build
  (sha256 `9fd66a4e...`, vermagic `6.18.64-1.qubes.fc41.x86_64`).
* **Ran the two-qube test live** (lab was idle: dom0 load 0.1). Throwaway pair `pb-verify-pf1` (backend) and
  `pb-verify-pf2` (frontend), created twice in sequence, both removed afterwards (`qvm-ls` shows 0 left).
  All test data was in tmpfs inside the qubes. Script `verify-platform-fable/orchestrate-verify.sh` (derived
  from `platform/scripts/orchestrate-2qube.sh`, extended) and `verify-platform-fable/purge-timing.sh`;
  logs `orchestrate-verify-run.log`, `purge-timing-run.log`.
* One extra throwaway HVM qube (`pb-verify-pf3`, removed) for a stubdomain CPU-time A/B
  (`stubdom-ab.sh`, `stubdom-ab-run.log`).
* Read-only measurements in the lab dom0 and in the real-hardware qube (`misc-measurements.txt`).

Evidence tiers used below: **source** (read at the exact tag), **lab** (nested Qubes 4.3.2 on AWS, counts are
meaningful, CPU time is inflated), **real hardware** (only this disposable qube's own kernel).
Nothing here was tested on a real dom0. Nothing was tested with real suspend to S3.

## Verdict table

| # | Finding in `platform.md` | Verdict | Main reason |
|---|---|---|---|
| 1a | Every blkback ring thread wakes ~10 times/s while idle | **CONFIRMED** (source + lab, re-measured) | Stock module in my backend qube: 9.59-9.62/s per ring; dom0: 48 rings, 471 ring wake-ups/s |
| 1b | Kernel patch removes the idle wake-ups and keeps behaviour | **CONFIRMED-WITH-CORRECTIONS**: works in the live two-qube test, but **not ready to send upstream or ship** | Two real defects found (one measured, one by source), see 1.3. Never tested in a real dom0 or with real S3 |
| 1c | `max_queues` stop-gap | **CONFIRMED** (source + lab ring counts); effect on real I/O speed unmeasured |
| 2 | dom0 "CAL" IPIs are mostly wake-up IPIs for ring threads | **CONFIRMED** and upgraded from correlation to a direct lab measurement | 1522 of 2455 CAL in 5 s (62 %) were wake-ups of ring threads |
| 3 | KFENCE 100 ms timer in every kernel; `kfence.deferrable=1` | Fact **CONFIRMED** (real hardware 9.6/s). Fix **CONFIRMED-WITH-CORRECTIONS** | The security wording is too rosy: deferrable does reduce sampling (lab: -35 % on an idle qube) and ties it to one CPU being awake. A maintainer decision, not a free win |
| 4 | Stubdomain QEMU refreshes the VGA every 30 ms with no viewer; 9-line patch | **CONFIRMED-WITH-CORRECTIONS** (source; lab A/B shows the display costs CPU, wake-up rate still not measurable). Patch logic correct by source, **never compiled** | Stays "source only, uncompiled, untested" until built into a stubdomain |
| 5 | `vm.compaction_proactiveness=0` in dom0 | Facts **CONFIRMED**; recommendation **DOWNGRADED** to "optional, lowest priority" | Gain is 2 wake-ups/s; the risk side was not measured (dom0 does stall in direct compaction: 922 times in 59 h in the lab) |
| 6 | "Checked, no problem found" table | Spot-checked items **CONFIRMED** | Ring counts, queue counts, config lines, clocksource, THP absence in PV dom0 |

## 1. xen-blkback idle wake-ups

### 1.1 The observation (CONFIRMED)

* Source: `blkback.c:120` `LRU_INTERVAL 100`, `:571-578` wait with that timeout, `:604-617` housekeeping.
  Line numbers in the report match `v6.18.64`.
* Lab, stock module in my own backend qube (2 rings): `9.62 / 9.61` wake-ups/s over 60 s, `9.60 / 9.61`
  over 100 s, `9.59 / 9.61` over 80 s (three separate runs).
* Lab dom0 now: 48 ring threads, 2354 `sched_waking` events for ring threads in 5 s = 471/s = 9.8 per ring.
  Stubdomains have 4 rings each (`2.xvda-0 ... 2.xvdd-0`), 2-vCPU qubes 8: the per-qube table is right.
* Arithmetic in the report re-done: 56 x 9.6 = 538; 538 / 725.5 = 74 %; 72 x 9.6 = 691. Correct.
* The "typical desktop ~700 wake-ups/s" figure is a lab-count extrapolation. It is sound as a count
  (a 100 ms timeout does not depend on nesting). No real-dom0 number exists; power savings are unmeasured.
* History: the 100 ms loop came with the persistent-grant LRU in 2013 (Roger Pau Monne); the reviewer
  (Konrad Wilk, 2013-03-04, linux-kernel) already asked for a design where the thread "would just sit there
  until kicked". Before that patch the thread slept with no timeout and resize was only noticed on the next
  request. I found no later upstream patch that removes the idle wake-up (mail-archive and web search only;
  lore could not be searched exhaustively).

### 1.2 Live two-qube test of the patched module (lab; PASS with one deviation)

Backend `pb-verify-pf1` (PVH, 2 vCPU, kernel 6.18.64-1.qubes.fc41), frontend `pb-verify-pf2`; 64 MiB
tmpfs-backed loop device attached with `qvm-block`; 2 queues, persistent grants on.

| Check | Stock 6.18.64 | Patched | Result |
|---|---|---|---|
| Idle ring wake-ups, 60 s | 9.62 + 9.61 /s | 0 + 0 /s (all 12 five-second windows 0) | PASS |
| Real I/O with checksums | (small I/O OK) | 6 x 32 MiB O_DIRECT write + read back with a new random pattern each pass, sha256 equal each time; 2 parallel buffered 16 MiB jobs (one per queue) verified after `drop_caches`: `HEAVYIO ok=8 bad=0 written=224MiB read=224MiB` | PASS |
| Wake-ups in the 100 s after heavy I/O | ~960 per ring | 2 and 4 in total (in the 60-65 s window: the purge), else 0 | PASS |
| Persistent grants before / after the unused interval (`log_stats` line) | `pg: 295` and `264` -> `0` and `0` | `pg: 295` and `265` -> `1` and `1` (the 1 is the probe read itself) | PASS |
| **When** unused grants are unmapped (ftrace on `xen_blkbk_unmap_purged_grants`; O_DIRECT reads at T, one more 4k read at T+5 s) | T+60.1 s and T+5+60.09 s | **T+62.2 s** and T+5+60.05 s | **DEVIATION**, see defect B |
| Memory-pressure kick (`drop_caches` with non-empty pools) | - | 9 `reclaim_memory` calls, 2 kicks (one per ring) at the first `drop_caches`, each ring woke twice; **no kick** at the second one (pools were emptied) | PASS |
| Online resize while rings sleep (`truncate` + `losetup -c`) | - | `VBD Resize ... new size 196608` logged while both rings were asleep (0 wake-ups in the 4 s before); under 0.7 s after `losetup -c` by two different clocks, so only an upper bound (the author's same-clock figure is 10 ms); frontend sees 196608 sectors, write + read back in the new area OK | PASS |
| Freezer (`pm_test=freezer`, `echo freeze > /sys/power/state`), idle rings | rc=0, kernel threads frozen in 0.026 s | rc=0, frozen in 0.001 s | PASS |
| Freezer while the frontend writes | - | rc=0; 100 frontend writes, 0 errors, slowest 5.37 s (the 5 s freeze) | PASS |
| 3 detach / attach cycles with verified I/O | - | all OK, detach 0.3-0.4 s | PASS |
| Size-poll work | - | 96 runs in 10 s with one VBD; 0 runs in 5 s once no VBD is left | PASS |
| Unload | `rmmod` OK | `rmmod` OK, stock module reloaded | PASS |
| Kernel log of both qubes (console logs in dom0) | | 0 lines matching `BUG:`, `WARNING:`, `Oops`, `Call Trace`, `refcount_t`, hung-task | PASS |

Limits of this test: a qube kernel as backend, not dom0; `pm_test=freezer` only (no device suspend, no S3,
no Qubes suspend scripts); 2 rings, one VBD; no fault injection; the frontend was a well-behaved Linux
blkfront (no malformed requests, no `-EACCES` path, no reconnect storms).

### 1.3 Code review of the patch, path by path

What holds (source, and where marked also exercised live):

* **Lost wake-up between frontend notify and sleep**: unchanged pattern. `blkif_notify_work()` sets
  `waiting_reqs` then `wake_up()`; the thread tests the condition inside `wait_event_*` after it is queued.
  `kicked` uses the same pattern. No path skips `xen_irq_lateeoi()`: the new `goto purge_gnt_list` is taken
  only when `waiting_reqs` is 0, and a notify that lands right after is seen by the next wait. (live: I/O
  during and after kicks, resize and freeze completed.)
* **Sleeping with no timeout is only chosen when nothing can change without a wake-up**: `inflight` is
  raised only by the thread itself (`blkback.c:1426`), the completion path puts pages back and frees the
  request before it drops `inflight` (`:681-697`), and `work_busy()` covers the deferred unmap, so
  "inflight == 0 and work idle" is stable until the next frontend event or kick.
* **`pending_free` wait** (second wait, still not freezable): it can only block when all requests are in
  flight, and then the first wait used the 100 ms timeout, so it is bounded as before.
* **`kthread_should_stop()` / disconnect**: `kthread_stop()` wakes the thread from the freezable wait;
  detach of an idle (sleeping forever) ring took 0.3 s live.
* **Freezer**: the claim "without the freezable wait suspend would fail" is right for 6.18
  (`kernel/freezer.c:147-177`: a kernel thread that is not `TASK_FREEZABLE` is only woken, and it would go
  back to sleep without reaching `try_to_freeze()`). With the patch the thread is frozen in place; a notify
  that arrives while frozen is not lost because the condition is re-checked after thaw (live: G2).
* **Shared size-poll work lifetime**: the work is static, re-arms only while the list is non-empty, the list
  entry is removed under the mutex in `xen_vbd_free()` before `fput()` and before the `blkif` is freed, and
  `cancel_delayed_work_sync()` runs at module exit. I found no use-after-free of the VBD or the work when
  the last VBD goes away (live: 0 runs after the last detach, clean `rmmod`).
* **`rings[]` lifetime**: v6.18.64 already swaps `blkif->rings` under `rings_lock` (`xenbus.c:140-145`,
  `:348-354`); the poll and `reclaim_memory()` take the read lock, so they cannot touch a freed array.
* **Security**: no change to request parsing, grant mapping or validation; no new xenstore node; a frontend
  gets no new way to wake or stall the thread. The cap on mapped grants per ring (`max_persistent_grants`)
  is unchanged, and a qube could always keep its grants mapped forever by touching them once a minute.
  No new cross-qube channel: one qube's activity does not wake another qube's rings.

Defects and corrections:

* **Defect A (source; not reproduced live; must fix): kick of a ring that is published but not yet
  initialised.** `xen_blkif_alloc_rings()` publishes `blkif->rings`/`nr_rings` under the write lock
  (`xenbus.c:140-145`) and only **afterwards** runs `init_waitqueue_head(&ring->wq)` (`:147-163`, the wait
  queue at `:151`). The new
  `xen_vbd_size_poll()` does `read_lock; if (blkif->nr_rings) xen_blkif_ring_kick(&blkif->rings[0])`, i.e.
  `wake_up()` on a zero-filled wait queue head (list pointers NULL) if it runs in that window while
  `vbd->size != vbd_sz(vbd)`. That is a NULL dereference in a dom0 kworker that holds
  `xen_vbd_size_poll_lock` and the read side of `rings_lock`; afterwards every VBD create/free and every
  ring (dis)connect in dom0 would block. The size mismatch is not short-lived in one case: a backing device
  resized while its frontend is **not connected** (for example the guest-side disk of an HVM qube whose PV
  drivers have not loaded, or never load) stays mismatched until a ring thread runs, so the poll tries the
  kick on every tick and the frontend's later connect opens the window. The window is a few instructions
  (longer if the xenwatch thread is preempted), so the chance is tiny, but the frontend chooses when to
  connect and can reconnect. Existing readers under the same lock only read counters, so the patch
  introduces this. Fix: initialise the rings before publishing them in `xen_blkif_alloc_rings()` (move the
  init loop above `write_lock()`), or only kick rings whose thread exists. No security impact demonstrated.
* **Defect B (measured): unused grants stay mapped longer than today, by up to about 4 s with the default
  60 s.** The patch says `persistent_grant_unused_seconds` "keeps its meaning". It sleeps with
  `schedule_timeout()` until the oldest grant expires; the timer wheel never fires early but rounds long
  timeouts up (`kernel/time/timer.c:104-114`: 4096 ms granularity for 32 s - 4 min at HZ=1000, 32 s
  granularity for 4 - 34 min). Live: stock unmapped at T+60.1 s, patched at **T+62.2 s**; the follow-up grant, with only 3 s left to wait, was on time (+60.05 s). So grants can
  stay mapped up to 1/8 longer than configured (4.1 s for 60 s; 32 s for a 10-minute setting). This does
  not give a qube anything new (it can keep its grants mapped forever by using them), so I see no security
  impact, but the commit message and the report's "no later than today" claim are wrong as written. Fix:
  sleep at most 7/8 of the remaining time and re-evaluate (about 4-5 wake-ups per expiry instead of 1), or
  use an hrtimer-based wait, or document the slack.
* **Correction C: resize detection now depends on ring 0 alone.** Today every ring thread checks the size;
  the poll kicks only `rings[0]`. If ring 0 is halted (`-EACCES` after a bogus ring index) or busy in a long
  drain, an idle device no longer notices the resize. Only affects an already misbehaving frontend; kick
  all rings to keep parity.
* **Correction D: runtime changes of module parameters** (documented in the patch) include *lowering*
  `persistent_grant_unused_seconds` or `max_buffer_pages` to free memory: idle rings will not act on it
  until their next wake-up. A `module_param_cb` that kicks all rings would keep today's behaviour.
* **Correction E: there is still polling.** The global size poll is 10 wake-ups/s in dom0 for as long as
  any VBD exists (measured 96 runs/10 s). Upstream may prefer no poll (the pre-2013 behaviour: resize is
  noticed on the next request) or a much slower one; Qubes' `qubes.ResizeDisk` (`head /dev/xvdb`, buffered,
  can be served from the page cache) is the reason the report kept 100 ms. Fair, but it should be stated in
  the commit message as the reason, because a maintainer will ask.
* **Correction F (evidence wording)**: the report's §1.6 table is accurate about what it did not exercise.
  After my run, these are now exercised in the lab: served requests with data check, grant expiry, the
  kick of a non-empty pool, freezer, unload. Still not exercised anywhere: dom0 as the backend, real
  suspend/resume (S3) with Qubes' suspend scripts, many rings, malformed frontends, memory pressure in a
  loaded dom0, kernels other than 6.18.64 (7.3.7/mainline: `git apply --check` only).
* The patch is a dom0 **kernel** change. Qubes would have to carry it in `qubes-linux-kernel` or get it
  upstream (xen-devel, maintainers Roger Pau Monne / Juergen Gross). It has no `Signed-off-by` yet.

Side observation, pre-existing and unchanged by the patch (source only, **no security impact
demonstrated**, not tested): the halt path `wait_event_interruptible(ring->shutdown_wq,
kthread_should_stop())` (`blkback.c:595-597`, after `do_block_io_op()` returns `-EACCES`) is a non-freezable wait
with no timeout in a thread that called `set_freezable()`. By the same freezer logic the report relies on,
a frontend that publishes a bogus ring index would leave a dom0 kernel thread that cannot be frozen, and
the next dom0 suspend attempt should fail with "Freezing ... failed" until that qube is shut down. If the
coordinator wants this checked it needs its own two-qube test (frontend kernel module that corrupts
`req_prod`, `pm_test=freezer` in the backend qube). I did not do that and make no claim.

### 1.4 `max_queues` stop-gap (CONFIRMED)

`/sys/module/xen_blkback/parameters/max_queues` is 10 in the lab dom0 (= CPUs), 2-vCPU qubes have 2 queues
per disk and stubdomains 1, as described. Halving the rings halves the idle wake-ups. The I/O cost of one
queue per disk was not measured by anyone; keep it labelled as an unmeasured trade-off.

## 2. CAL IPIs (CONFIRMED, now measured directly in the lab)

5 s in the idle lab dom0 with a private ftrace instance (`ipi-attr.sh`): 2455 CAL interrupts (491/s);
2520 `ipi_send_cpu` events, 2317 of them from `ttwu_queue_wakelist` (wake-up of a task on an idle CPU);
**1522 of those woke a blkback ring thread** (62 % of all CAL; next: rcu_preempt 234, unbound kworkers 165,
qmemmand 153, xenstored 78). 65 % of ring-thread wake-ups needed an IPI. So the report's attribution is
right. Two corrections: the share is "about 60 %", and the report's own small-qube comparison (22 vs 7-8
CAL/s) is not evidence either way; in my same-qube A/B the whole-qube CAL rate was 18/s (stock), then 48/s
and 12/s (patched) in different windows, i.e. dominated by unrelated activity.

## 3. KFENCE timer

* Facts CONFIRMED: `config-base:11805-11809` (`CONFIG_KFENCE=y`, interval 100, 255 objects, DEFERRABLE and
  STATIC_KEYS off, i.e. the Fedora defaults; nothing in `config-qubes`); `mm/kfence/core.c:860-877`,
  `:926-929`. Real hardware (this qube, kernel 7.3.4-1.qubes.fc41): `deferrable=N`, 96 runs of
  `toggle_allocation_gate` in 10 s. Lab dom0: enabled, 1,581,297 sampled allocations in 212,680 s, 0 bugs.
* Measured effect (lab, the report's own A/B, arithmetic re-done): KFENCE work 9.6/s -> 5.9-6.5/s, timer
  interrupts 82.2 -> 65.3/s, context switches 73.0 -> 64.7/s per idle qube. Note the timer-interrupt drop
  (17/s) is larger than the 9.6/s the KFENCE timer can explain by itself; it is 3 versus 2 samples on
  different boots. Treat "about 10 fewer timer wake-ups per idle kernel" as the supported number. No
  real-hardware after-measurement exists.
* Security relevance, corrected:
  * KFENCE is a sampling **detector** (heap out-of-bounds, use-after-free, invalid free). It reports to the
    kernel log; Qubes does not collect these reports and does not panic on them, and no isolation property
    depends on it. So it is not one of the brief's protected features. But it is treated as hardening by
    others: Kicksecure/Whonix `security-misc` sets `kfence.sample_interval=100` explicitly and cites the
    KSPP recommendation (`etc/default/grub.d/40_kernel_hardening.cfg`).
  * The report says KFENCE "stays enabled with the same 100 ms sample interval while the system is doing
    work". That is too strong. A deferrable timer sits on **one** CPU and only expires when that CPU is
    awake. The lab qube lost 32-38 % of its sampling slots while idle. If the vCPU that holds the timer
    sleeps while another vCPU is allocating, sampling pauses for that time; this mixed-load case was not
    measured. Upstream's own help text says "at the risk of a less predictable sample interval" and
    "Say N if you are unsure".
  * Net: detection is reduced somewhat, mostly when little is happening. It is a real trade-off that the
    Qubes kernel maintainers should decide, not a change with "no security aspect". If adopted, prefer the
    boot option (`kfence.deferrable=1`, easy to revert per qube) over the config change.

## 4. Stubdomain VGA refresh

* Does QEMU really refresh every 30 ms with no viewer? **By source, yes.** QEMU version is 11.1.3
  (`qubes-vmm-xen-stubdom-linux/Makefile.vars:1`). The listener is registered at display init
  (`qubes-gui.c:613-616`) with a `dpy_refresh` hook (`:453-456,593`) and `update_interval` 0, regardless of
  whether a GUI daemon is connected; `ui/console.c:125-144` then creates the timer and `:99-123` re-arms it
  with `GUI_REFRESH_INTERVAL_DEFAULT` (30 ms). Each tick runs the VGA update; the result is dropped while
  `init_done` is 0 (`:423-424`). Lab: sys-usb's device model runs with `-device VGA ... -display
  qubes-gui,domid=0`, and no `qubes-guid` is attached to stubdomain ids 2 and 4.
* Could the wake-up rate be measured? **No.** `xentrace` fails in this Xen build ("Function not
  implemented"), so nobody has counted stubdomain wake-ups. What I could measure (lab, one throwaway HVM
  qube, idle, no viewer, libxc CPU time of the stubdomain):
  | Stubdomain of | Display setup | Stubdomain CPU time |
  |---|---|---|
  | sys-usb, sys-net (running for 2.5 days) | VGA + `-display qubes-gui`, no viewer | 2.4 and 2.7 ms per second (30 s sample) |
  | `pb-verify-pf3`, 2.5-4 min after start | VGA + `-display qubes-gui`, no viewer | 17.1, 21.4, 25.6 ms per second (three 30 s windows) |
  | `pb-verify-pf3`, 2.5-4 min after start | `video-model=none` (no VGA, QEMU `-display none`, so no refresh timer) | 0.26, 0.25, 0.23 ms per second |

  So in the lab the emulated display accounts for about 90 % or more of an idle stubdomain's CPU time. This
  supports the finding, with limits: `video-model=none` removes the VGA device as well as the refresh timer,
  the guest was busier in the VGA run (3.6-4.3 s vs 2.3-2.4 s guest CPU per 30 s), CPU time is inflated by
  nesting, and it is not a count of wake-ups. It is an upper bound on what the patch can save, not a test
  of the patch. The "33 wake-ups/s" figure remains a source-derived number.
* Does the patch restore 30 ms at once when a GUI daemon connects (Windows qubes, `gui-emulated`, debug,
  `qvm-start-gui --force-stubdomain`)? **By source, yes.** `qemu_console_listener_set_refresh()`
  (`ui/console.c:653-662`) calls `timer_mod(gui_timer, last_update + interval)` when the interval gets
  shorter and no refresh is running; with `last_update` up to 3 s old that is in the past, so the timer
  fires on the next main-loop turn. The patch calls it where `init_done = 1` is set (`:687`), from the
  vchan fd handler, not from inside a refresh. Going idle again on disconnect (`:476`) matches how
  `qvm-start-daemon` kills the stubdomain viewer once the qube's own agent connects. A mode change while
  idle is picked up on the first tick after connect (window is created from the current surface, then
  resized by `qubesgui_pv_switch`). I found no path that shows the display without `init_done`.
* Is it compiled anywhere? **No.** Not in `platform/build/`, not in a stubdomain image, not by me (it needs
  the full stubdomain QEMU build; the disk is nearly full). The only checks are the diff itself (+9 lines,
  nothing else changed) and that the function and both constants exist with matching types in QEMU 11.1.3
  (`include/ui/console.h:39-40,280`). Evidence tier stays **source only: uncompiled, untested**. It must be
  built and tested with a Windows/emulated-GUI HVM before it is proposed.
* Security: change is inside the stubdomain's display code; dom0's GUI daemon is untouched. Agreed.

## 5. `vm.compaction_proactiveness = 0` in dom0

* Facts CONFIRMED: PV dom0 has no `/sys/kernel/mm/transparent_hugepage`, `thp_fault_alloc 0`,
  `vm.compaction_proactiveness = 20`, `kcompactd0` woke 20 times in 10 s; `mm/compaction.c:33` and the
  "no timeout when proactiveness is 0" branch exist. Proactive compaction targets huge-page-order blocks
  (`:76`, `:2200`) which a PV dom0 cannot use as THP.
* Downside check: dom0 does need high-order pages sometimes. The lab dom0 shows `compact_stall 922`,
  `compact_fail 491`, `compact_success 431` in 59 h (direct compaction by allocating tasks; the lab has no
  real GPU, so a real dom0 with i915/amdgpu/nouveau and Xorg is likely busier). With proactiveness 0,
  on-demand compaction and the kswapd-triggered kcompactd still run, and kernels before 5.9 had no
  proactive compaction at all, so I expect no functional break. But background compaction for order 9 also
  frees lower orders as a side effect, and nobody measured whether stalls go up without it.
* Verdict: gain is 2 wake-ups/s out of about 730 task wake-ups/s in the idle lab dom0, risk is small but unmeasured. Keep it as an
  optional last item; if shipped, make it conditional on PV (THP directory absent) so that a future PVH
  dom0 is not affected.

## 6. Spot checks of "no problem found" items (CONFIRMED)

Ring and queue counts, `current_clocksource=tsc` (real hardware), the `kernel.spec.in:528-541`
kernelopts lines (`stable-6.18`), the `qvm_start_daemon.py` stubdomain-viewer logic, KFENCE config lines.
I did not re-check netback, balloon, cpufreq, credit2 or the LVM/dm-crypt rows.

## 7. Corrections the author should apply to `platform.md`

1. §1.4/§1.7: replace "persistent grants are still unmapped after `persistent_grant_unused_seconds`" with
   the measured behaviour (up to 1/8 late with the patch as written) or fix the patch (defect B).
2. Add defect A (uninitialised-ring kick) to the patch's known issues and fix it before any submission.
3. §1.6: add the two-qube results (this file, §1.2) and keep the "not tested in dom0 / real S3" limit.
4. §2: use the measured 62 % share; drop the small-qube CAL comparison as support.
5. §3: reword the security argument as in §3 above; give the benefit as "about 10 timer wake-ups/s per
   idle kernel, lab: KFENCE work -35 %", lab only.
6. §4: state plainly "never compiled"; add that the wake-up rate cannot be measured in this lab at all
   (no xentrace), and the CPU-time A/B numbers.
7. §5: mention the direct-compaction stall counters and make the sysctl PV-conditional.
8. §8: this review was done by anthropic/claude-fable-5-2 only. A google/gemini-4-carbon review is
   separate; do not count this one for both.

## 8. Files

`verify-platform-fable/`: `orchestrate-verify.sh` + `orchestrate-verify-run.log` (full two-qube run),
`purge-timing.sh` + `purge-timing-run.log` (grant expiry timing, stock vs patched),
`ipi-attr.sh`, `stubdom-ab.sh` + `stubdom-ab-run.log`, `misc-measurements.txt`, `tr.sh`, `xt-parse.py`
(unused: xentrace is not available), `src/` (single kernel files at v6.18.64).

Lab side effects: three throwaway qubes created and removed (`pb-verify-pf1/2` twice, `pb-verify-pf3`
once); two short-lived private ftrace instances in dom0 (removed); `/tmp/pb-verify-pf` in dom0 (removed at
the end); the qubes' console logs stay in dom0 `/var/log/xen/console/guest-pb-verify-pf*.log`. One failed
`xentrace` attempt (rejected by Xen, nothing changed). One accident, no damage: a watcher I started too late sent `SIGSTOP` to my own orchestrator while
it was already cleaning up; it was resumed 3 s later and the clean-up completed.
