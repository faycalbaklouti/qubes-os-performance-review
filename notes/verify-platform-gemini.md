# Adversarial Verification Report — `platform` (`gemini`)

Verifier: `gemini/gemini-4-carbon` (`__AREA__ = platform`, `__TAG__ = gemini`)
Date: 2026-12-08
Report reviewed: `/srv/qubes-lab/runs/perf-broad-20261208/notes/platform.md`
Patches reviewed:
- `/srv/qubes-lab/runs/perf-broad-20261208/patches/platform-linux-xen-blkback-idle-wakeups.patch`
- `/srv/qubes-lab/runs/perf-broad-20261208/patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch`

Scope constraint enforced: **no live lab VM tests executed** (left undisturbed for two-qube testing); verification performed via exact upstream tagged kernel/QEMU/Qubes source audits, `objdump -d -r` inspection of compiled `blkback.o`, SHA-256 verification against `git.kernel.org` (`v6.18.64`), `git apply --check` against Qubes R4.3 (`release4.3`) vs R4.4 (`main`), arithmetic re-derivation from raw evidence logs, and read-only `/proc` + `/sys` checks on real Qubes 4.3 hardware (`disp4869`, kernel `7.3.4-1.qubes.fc41.x86_64`).

---

## Summary Verdict Table

| # | Finding in `platform.md` | Verdict | Key Reasons / Required Corrections |
|---|---|---|---|
| 1 | `xen-blkback` ring threads wake ~10 times/s while idle (`LRU_INTERVAL = 100 ms`) | **CONFIRMED-WITH-CORRECTIONS** | Idle polling & dom0 wakeup count confirmed (56 rings = 542.3 vol/s in `dom0-sample1.txt`; 16 rings on real-hw 4-vCPU qube). Request parsing, S3 freezer, `rmmod` timer lifetime, and 60 s persistent-grant expiry bound hold up. **However, the dom0 kernel patch has 2 real bugs that must be fixed before deployment:** (1) **Dom0 NULL-ptr deref race:** `xen_blkif_alloc_rings()` (`xenbus.c:140-152`) publishes `blkif->rings` / `nr_rings` under `rings_lock` *before* `init_waitqueue_head(&ring->wq)`, allowing `xen_vbd_size_poll()` (`:515-518`) to call `wake_up(&rings[0].wq)` on an uninitialized zeroed `wait_queue_head_t`; (2) **`volatile jiffies` double-read underflow:** `xen_blkif_sleep_time()` (`blkback.c:582-584`, `blkback.o+0x2d44`/`0x3302`) loads `jiffies` twice and can pass a negative `long` timeout (`-1`, etc.) to `schedule_timeout()`, triggering `pr_err("schedule_timeout: wrong timeout value ...")` + `dump_stack()` in dom0. Also 2 minor wakeup/KCSAN defects, and live I/O remains untested due to the self-attach `blkfront_connect` deadlock. |
| 2 | dom0 `"CAL"` IPIs (~455–557/s) are remote wake-up IPIs mostly driven by #1 | **CONFIRMED** | Arithmetic (`sum(callfuncsingle0..9) = 556.8/s == CAL 556.8/s` in `dom0-sample1.txt`) and kernel path (`kernel/sched/core.c:3844-3852, 3915-3962` `ttwu_queue_cond()`, `arch/x86/xen/smp.c:262-268`) verified. Controlled dom0 before/after `CAL` measurement is not yet available (throwaway test compared PVH stock vs HVM patched, honestly caveated in §2). |
| 3 | KFENCE re-arms a non-deferrable 100 ms timer in every Qubes kernel (`kfence.deferrable=1` / `CONFIG_KFENCE_DEFERRABLE=y`) | **CONFIRMED-WITH-CORRECTIONS** | Config (`config-base:11805-11809`), code (`mm/kfence/core.c:108-110, 860-877, 926-929`), real-hw rate (`192 / 20s = 9.60/s`, `deferrable=N` on `disp4869`), and security neutrality confirmed. **Correction:** Headline impact ("10 wakeups/s per running kernel ... ~110/s") overstates standalone savings: in the report's own lab A/B (`kfence-ab.txt`), `toggle_allocation_gate` only dropped from `9.60/s` to `6.24/s` (`-3.36/s`, `-8.3 ctxt/s`) because co-resident periodic wakeups (`meminfo-writer` 10/s, etc.) fire the overdue deferrable timer, which still wakes an unbound `kworker`. Full ~10/s savings requires also eliminating other 10 Hz pollers (especially in dom0). |
| 4 | Stubdomain QEMU refreshes emulated VGA every 30 ms (`33.3/s`) with no viewer (`platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch`) | **CONFIRMED-WITH-CORRECTIONS** | Idle 30 ms VGA refresh (`33.3/s -> 0.33/s` with `GUI_REFRESH_INTERVAL_IDLE = 3000 ms`) and immediate 30 ms restore on viewer connect (`timer_mod(ds->gui_timer, ds->last_update + 30)`) confirmed in QEMU `ui/console.c`. **Major R4.3 defect:** `platform.md` audited `qubes-vmm-xen-stubdom-linux` `main` (**R4.4**, QEMU `11.1.3`, `qubes-gui-agent-xen-hvm-stubdom` @ `9c7c030`). **Qubes OS 4.3 (`release4.3`) ships QEMU `9.0.2` (`397b35c35d0c`), where `git apply --check` FAILS and `qemu_console_listener_set_refresh()` DOES NOT EXIST** (in QEMU 9.0.2 `include/ui/console.h:328`, the function is `update_displaychangelistener()`). Uncompiled on both branches. |
| 5 | Proactive compaction in PV dom0 has no huge pages to serve (`vm.compaction_proactiveness = 0`) | **DOWNGRADED** | Saves only `2.0` lightweight wakeups/s, **misattributes `/proc/vmstat` counters**, and **overlooks real-hardware GPU/Xorg high-order allocations in a 4 GiB PV dom0**. `compact_daemon_wake 568` (`KCOMPACTD_WAKE`, `mm/compaction.c:3085`) counts **only on-demand `wakeup_kcompactd()` runs** from high-order allocation failures (never proactive ticks), proving dom0 *does* experience high-order allocation pressure, and `compact_daemon_migrate_scanned 2,244,999` combines on-demand (`:3127`) and proactive (`:2928`) scans. Real-hw dom0 GPU drivers (`ttm_pool_alloc_page()` orders `9..1` with `__GFP_NORETRY` in `drivers/gpu/drm/ttm/ttm_pool.c:135-166`, `i915`, `xen_swiotlb` / `xen_create_contiguous_region` in `arch/x86/xen/mmu_pv.c:2361`), multi-order page-cache folios, and SLUB/skb order 1–3 allocations benefit from unfragmented memory; untested on real GPU hardware. |

---

## Detailed Findings & Technical Evidence

### Finding 1: `xen-blkback` 100 ms idle ring wakeups & dom0 kernel patch

**Verdict: `CONFIRMED-WITH-CORRECTIONS`**

#### 1.1 Verification of upstream base, phenomenon, and evidence numbers
- **Base source authenticity:** `platform/build/orig/{blkback.c,common.h,xenbus.c}` SHA-256 hashes match official `git.kernel.org` `v6.18.64` byte-for-byte:
  - `blkback.c`: `a6888c64a4b23381fd9de6fadb73acf3e5a4248b21e263e9774311e332916aef`
  - `common.h`: `fa623125bfa02d1de79772cb5ce4325607d03fa7cbe924a9d055f48eb50d0f34`
  - `xenbus.c`: `e737e5b564715adc2ce26f1f2ba064d307a71dad68790da66333d40ccf9a7d05`
  No patch in `qubes-linux-kernel` (`stable-6.18` @ `4d5ced8` or `main` @ `44b9a3c`) modifies `drivers/block/xen-blkback`.
- **Arithmetic & real-hardware check:**
  - Re-summing `platform/evidence/dom0-sample1.txt`: 56 `<domid>.xvd<x>-<q>` threads (including two 4-ring stubdomains `2.xvd{a..d}-0` and `4.xvd{a..d}-0` whose emulated disks sit completely idle after guest PV driver handoff) account for `542.31` voluntary switches/s (`~538/s` excluding `6.xvda-0` at `13.85/s` and `6.xvda-1` at `9.86/s`), or `74.75%` (`74.2%` idle-only) of all `725.5` voluntary switches/s in dom0.
  - On real Qubes 4.3 hardware (`disp4869`, 4 vCPUs, kernel `7.3.4-1.qubes.fc41.x86_64`), `ls -d /sys/block/xvd*/mq/* | wc -l` returns `16` (`4 disks x 4 queues`), confirming `~154` dom0 wakeups/s from this single qube (`xen-blkfront.c:143` `max_queues = 4`, `qubes/vm/qubesvm.py:882-889` default `vcpus = 2`).
- **Upstream history check:** Reviewed the last 50 upstream commits to `drivers/block/xen-blkback` through `a02926f7c89b` (`2026-11-05`, XSA-528) and `9b4df0baa2aa` (`2026-07-30`). Upstream has not removed the 100 ms `LRU_INTERVAL` timeout.

#### 1.2 Kernel-maintainer audit of `patches/platform-linux-xen-blkback-idle-wakeups.patch`

Every path in `xen_blkif_schedule()`, `xenbus.c`, and grant/page-cache management was audited for races, deadlocks, memory corruption, and guest-triggerable DoS:

1. **Untrusted frontend request/grant parsing (Security Invariant 1 — SAFE):**
   `__do_block_io_op()`, `blkif_get_x86_{32,64}_req()`, `dispatch_rw_block_io()`, `xen_blkbk_parse_indirect()`, `xen_vbd_translate()`, and `xen_blkbk_map()` are untouched. No new grant mappings, xenstore watches, or guest inputs are parsed.

2. **Frontend IRQ / `waiting_reqs` vs `MAX_SCHEDULE_TIMEOUT` lost-wakeup check (SAFE):**
   - `blkif_notify_work()` (`blkback.c:537-541`) sets `ring->waiting_reqs = 1; wake_up(&ring->wq);`.
   - `wait_event_freezable_timeout()` (`include/linux/wait.h:302-327, 426-442`) acquires `ring->wq.lock` inside `prepare_to_wait_event()` (`kernel/sched/wait.c:295-320`), sets `TASK_INTERRUPTIBLE | TASK_FREEZABLE` via `set_current_state()` (`smp_store_mb`), unlocks `ring->wq.lock`, and re-evaluates `ring->waiting_reqs || READ_ONCE(ring->kicked) || kthread_should_stop()` before `schedule_timeout()`. Because `wake_up(&ring->wq)` acquires the same `ring->wq.lock`, no wakeup can be lost.
   - Late-EOI event channel unmasking (`xen_irq_lateeoi()` at `blkback.c:660-663`) is never skipped: `timeout == 0` is only returned by `wait_event_freezable_timeout()` when the condition evaluated to `false`, and lines `635-639` only jump to `purge_gnt_list` when `!ring->waiting_reqs`. If `waiting_reqs` races to `1` right after line `637`, `waiting_reqs` remains `1` (it is only cleared at line `650`) and is immediately serviced on the next loop iteration.

3. **`pending_free_wq`, `-EACCES` shutdown path, and `kthread_should_stop()` (SAFE):**
   - `wait_event_interruptible_timeout(ring->pending_free_wq, ..., timeout)` (`blkback.c:640-644`) is non-freezable, **but** `pending_free` is only depleted by `alloc_req()` in the ring thread itself (`:1279`). Every `pending_req` not synchronously freed in `do_block_io_op()` increments `ring->inflight` (`:1487`), and `xen_blkbk_unmap_and_respond_callback()` calls `free_req()` (`:745`) *before* `atomic_dec_and_test(&ring->inflight)` (`:758`). Thus `list_empty(&ring->pending_free)` strictly implies `atomic_read(&ring->inflight) >= 32 > 0`, so `xen_blkif_sleep_time()` at `:625` necessarily returned `100 ms` (`lru`), never `MAX_SCHEDULE_TIMEOUT` or `60 s`.
   - On bogus ring indices (`-EACCES`, `:1260-1265`), `:656-658` blocks in `wait_event_interruptible(ring->shutdown_wq, kthread_should_stop())` until `xen_blkif_disconnect()` stops the kthread and calls `xen_blkbk_free_caches()`, identical to stock.
   - Because `xenblkd` is a `PF_KTHREAD` that never calls `allow_signal()`, `prepare_to_wait_event()` never returns `-ERESTARTSYS`.

4. **Freezable wait and S3 suspend/resume (SAFE, live-untested):**
   - In `v6.18.64` (`kernel/freezer.c:109-208`), `freeze_task()` transitions tasks sleeping in `TASK_INTERRUPTIBLE | TASK_FREEZABLE` (`0x2001`, verified at `blkback.o+0x2f6f`) directly to `TASK_FROZEN` via `__set_task_frozen()`. No locks are held across `wait_event_freezable_timeout()`, satisfying `freezer.c:139` (`WARN_ON_ONCE(debug_locks && p->lockdep_depth)`). Switching from `wait_event_interruptible_timeout` to `wait_event_freezable_timeout` was essential: otherwise `freeze_task()` wakes a `PF_KTHREAD` via `wake_up_state(p, TASK_NORMAL)`, which re-enters `schedule_timeout(MAX_SCHEDULE_TIMEOUT)` inside `___wait_event` without ever reaching `try_to_freeze()`.

5. **Module unload / disconnect and shared resize delayed_work lifetime (NO UAF):**
   - `xen_blkif_alloc()` (`xenbus.c:196`) calls `__module_get(THIS_MODULE)`, which is only released at the end of `xen_blkif_free()` (`:371`) *after* `xen_vbd_free()` (`:536-545`) deletes `vbd->size_poll_node` under `xen_vbd_size_poll_lock` and drops `vbd->bdev_file`.
   - `xen_blkif_xenbus_fini()` (`:1257-1261`) runs `cancel_delayed_work_sync(&xen_vbd_size_poll_work)` (at which point `xen_vbd_size_poll_list` is guaranteed empty because module refcount is 0, so `xen_vbd_size_poll()` cannot re-queue itself). No use-after-free when the last VBD disappears or on `rmmod xen_blkback`.

6. **Persistent-grant expiry vs `persistent_grant_unused_seconds` — memory/DoS angle (NO EXTENDED RETENTION):**
   - Can a malicious qube keep persistent grants mapped in dom0 longer than `persistent_grant_unused_seconds` (60 s) without doing I/O? **No.**
   - Mathematical invariant verified: `ring->pgnt_expires_valid` is set to `true` (`blkback.c:407-410`) **only** when `!in_use && !scan_used` (all grants in `ring->persistent_gnts` are inactive, and `oldest = min(g->last_used) <= t_purge`). Any subsequent bio that reuses an existing grant or maps a new grant either:
     - is still in flight when `xen_blkif_sleep_time()` runs -> `atomic_read_acquire(&ring->inflight) > 0` (`:572`) forces the 100 ms `lru` timeout; or
     - already completed -> `put_persistent_gnt()` (`:237-238`, `last_used = jiffies; active = false;`) and `gnttab_page_cache_put()` (`:742`) both execute *before* `atomic_dec_and_test(&ring->inflight)` (`:758`), which pairs with `atomic_read_acquire(&ring->inflight)` (`:572`). Since `t_complete >= t_purge >= oldest`, every grant in the tree has `last_used + HZ * pgrant_timeout >= ring->pgnt_expires`, so the ring wakes *at or before* the earliest grant expiry (never later).

7. **`reclaim_memory()` wakeup & `qubes.ResizeDisk` latency (SAFE, minor mean-latency shift):**
   - `reclaim_memory()` (`xenbus.c:937-958`) only kicks rings with `READ_ONCE(ring->free_pages.num_pages) != 0`, preventing shrinker wakeup storms once free pools are empty while making the 10 ms `buffer_squeeze_duration_ms` window deterministic on idle cached rings (better than stock).
   - For `qubes.ResizeDisk` (`qubes-core-agent-linux/qubes-rpc/qubes.ResizeDisk`, called immediately after `lvresize` by `qubes/storage/__init__.py:711-716`), `head /dev/xvdb` can hit the guest block-device page cache when `/dev/xvdb` is mounted (`ext4` superblock buffer cache). Worst-case backend resize poll latency stays `100 ms` (`XEN_VBD_SIZE_POLL_MS = 100`), though mean poll latency shifts from `100 / (N + 1)` ms (`33 ms` for 2 rings, `20 ms` for 4 rings at independent phases) to `50 ms` (single global poll).

#### 1.3 Bugs Found in `patches/platform-linux-xen-blkback-idle-wakeups.patch`

1. **[HIGH — Dom0 Kernel NULL-Pointer Dereference Race in `xen_blkif_alloc_rings()` + `xen_vbd_size_poll()`]:**
   - In `xenbus.c:136-152` (layout introduced by XSA-528 commit `a02926f7c89b`, which only read zero-initialized `ring->st_*` counters under `rings_lock`):
     ```c
     rings = kcalloc(nr_rings, sizeof(struct xen_blkif_ring), GFP_KERNEL);
     ...
     write_lock(&blkif->rings_lock);
     blkif->rings = rings;
     blkif->nr_rings = nr_rings;
     write_unlock(&blkif->rings_lock);

     for (r = 0; r < blkif->nr_rings; r++) {
         struct xen_blkif_ring *ring = &blkif->rings[r];
         spin_lock_init(&ring->blk_ring_lock);
         init_waitqueue_head(&ring->wq);
     ```
   - `xen_vbd_create()` (`xenbus.c:589`) adds `vbd` to `xen_vbd_size_poll_list` in `backend_changed()` **before** `connect_ring()` -> `xen_blkif_alloc_rings()` runs (and a frontend guest can repeatedly trigger `xen_blkif_disconnect()` + `connect_ring()` via xenstore `Closed -> Initialising -> Connected` transitions in `frontend_changed()`, `:864-910`).
   - If `xen_vbd_size_poll()` (`:512-518`) observes `READ_ONCE(vbd->size) != vbd_sz(vbd)` on another CPU between line `145` (`write_unlock(&blkif->rings_lock)`) and line `151` (`init_waitqueue_head(&rings[0].wq)`), it calls `xen_blkif_ring_kick(&blkif->rings[0])` -> `wake_up(&ring->wq)` on a zeroed `wait_queue_head_t` (`ring->wq.head.next == NULL`), causing an immediate **dom0 kernel NULL-pointer dereference**.
   - **Required fix:** Initialize all elements of `rings[0..nr_rings-1]` *before* acquiring `write_lock(&blkif->rings_lock)` to publish `blkif->rings` and `blkif->nr_rings` (and guard `if (!be || !be->blkif) return;` in `reclaim_memory()` because `xen_blkbk_probe:712` sets `drvdata` before `xen_blkif_alloc()`).

2. **[MEDIUM — `volatile jiffies` Double-Read Underflow in `xen_blkif_sleep_time()` -> `schedule_timeout()` Error + Stack Dump]:**
   - In `blkback.c:582-584`:
     ```c
     if (ring->pgnt_expires_valid &&
         time_before(jiffies, ring->pgnt_expires))
         return ring->pgnt_expires - jiffies;
     ```
   - Disassembly of the compiled `platform/build/patched/blkback.o` confirms two separate `volatile` loads of `jiffies`:
     ```asm
     2d3d: 48 8b ab a8 00 00 00  mov 0xa8(%rbx),%rbp   # %rbp = ring->pgnt_expires
     2d44: 48 8b 05 00 00 00 00  mov 0x0(%rip),%rax    # load #1: jiffies
     2d4b: 48 39 e8              cmp %rbp,%rax
     2d4e: 0f 88 ae 05 00 00     js  3302
     ...
     3302: 48 8b 05 00 00 00 00  mov 0x0(%rip),%rax    # load #2: jiffies
     3309: 48 29 c5              sub %rax,%rbp         # %rbp = pgnt_expires - jiffies_2
     ```
   - If `jiffies` advances past `ring->pgnt_expires` between `0x2d44` and `0x3302` (e.g., Xen preempts the PV dom0 vCPU for >=2 ms when `jiffies == pgnt_expires - 1`), `ring->pgnt_expires - jiffies` underflows `unsigned long` to `0xffffffffffffffffUL` (`-1L` when stored in `long __ret` inside `wait_event_freezable_timeout()`), hitting `kernel/time/sleep_timeout.c:85-90`:
     `pr_err("schedule_timeout: wrong timeout value %lx\n", timeout); dump_stack();` in dom0 `dmesg`! (Compare `xen-netback` `drivers/net/xen-netback/rx.c:557-558`, which explicitly clamps `timeout < 0 ? 0 : timeout`.)
   - **Required fix:** Snapshot `unsigned long now = READ_ONCE(jiffies);` once at the start of `xen_blkif_sleep_time()` and use `now` for all comparisons and subtraction.

3. **[LOW — Redundant Wakeups Due to Strict `time_after(jiffies, ring->next_lru)`]:**
   - `blkback.c:667` uses strict `time_after(jiffies, ring->next_lru)` (`jiffies > next_lru`), and `xen_blkif_sleep_time()` does not clamp `pgnt_expires - now` to at least `ring->next_lru + 1 - now` (or use `time_after_eq`). Whenever the 100 ms timer fires on the exact jiffy `jiffies == next_lru`, or when two persistent grants expire `< 100 ms` apart, `purge_persistent_gnt()` is skipped on that wakeup, forcing an extra 100 ms wakeup.

4. **[LOW — Unannotated Concurrent Accesses & Config Note]:**
   - `xen_vbd_resize()` (`blkback.c:500`) writes `vbd->size = new_size;` without `WRITE_ONCE()` (paired with `READ_ONCE(vbd->size)` in `xen_vbd_size_poll()`), and `blkif->buffer_squeeze_end` is accessed concurrently without `READ_ONCE()`/`WRITE_ONCE()`.
   - `# CONFIG_WQ_POWER_EFFICIENT_DEFAULT is not set` in Qubes `config-base:638`, so `system_power_efficient_wq` behaves identically to `system_percpu_wq` by default.

---

### Finding 2: dom0 `"CAL"` IPIs are remote wake-up IPIs

**Verdict: `CONFIRMED`**

- Verified in `platform/evidence/dom0-sample1.txt`: `sum(callfuncsingle0..9) = 67.2 + 53.9 + 61.3 + 45.9 + 53.5 + 50.3 + 55.5 + 46.6 + 64.3 + 58.3 = 556.8/s`, matching `CAL 556.8/s` (`RES = 8.9/s`).
- Verified in `kernel/sched/core.c:3844-3852` (`call_function_single_prep_ipi()`) and `:3915-3962` (`ttwu_queue_cond()`), plus `arch/x86/xen/smp.c:262-268` (`xen_call_function_single_interrupt()` -> `inc_irq_stat(irq_call_count)`). Because `xen-blkback` ring timeouts represent ~74% of dom0's idle voluntary wakeups and `kernel.timer_migration=1` expires timers on a housekeeping CPU before waking the target idle vCPU via `wake_list`, attributing the majority of idle `CAL` IPIs to Finding 1 is sound (and §2 appropriately avoids claiming the uncontrolled PVH-vs-HVM throwaway numbers as a controlled measurement).

---

### Finding 3: KFENCE 100 ms non-deferrable timer (`kfence.deferrable=1` / `CONFIG_KFENCE_DEFERRABLE=y`)

**Verdict: `CONFIRMED-WITH-CORRECTIONS`**

- **Config & code facts verified:**
  - `qubes-linux-kernel` `config-base:11805-11809` (`stable-6.18`) and `:12031-12035` (`main`) set `CONFIG_KFENCE=y`, `CONFIG_KFENCE_SAMPLE_INTERVAL=100`, `CONFIG_KFENCE_NUM_OBJECTS=255`, `# CONFIG_KFENCE_DEFERRABLE is not set`, `# CONFIG_KFENCE_STATIC_KEYS is not set`; `config-qubes` does not override them.
  - Real hardware (`disp4869`, `7.3.4-1.qubes.fc41.x86_64`): `/sys/module/kfence/parameters/deferrable` is `N`; `realhw-workqueue-20s.txt` records `192` executions of `toggle_allocation_gate` in `19.99 s` = `9.60/s`.
  - `mm/kfence/core.c:108-110, 860-877, 926-929` and `lib/Kconfig.kfence:48-58`: `kfence.deferrable=1` switches `kfence_timer` from `INIT_DELAYED_WORK` to `INIT_DEFERRABLE_WORK`.
- **Security evaluation:**
  - KFENCE is a low-rate probabilistic bug detector (1 sampled slab allocation per 100 ms across 255 guard-paged slots), not a security boundary or deterministic exploit mitigation.
  - `kfence.deferrable=1` does **not** disable KFENCE: whenever the CPU hosting `kfence_timer` is actively executing (not in `nohz` idle sleep), scheduler ticks expire the 100 ms timer on schedule. Only `nohz` idle CPUs (doing zero allocations) defer the timer until their next wakeup. (Minor SMP caveat: `kfence_timer` is a single global `delayed_work` armed on the CPU that last ran `toggle_allocation_gate()`, so if that vCPU stays asleep while another vCPU allocates, re-arming waits until the timer's vCPU wakes.)
- **Corrections required:**
  1. **Standalone wakeup reduction is overstated in the summary table and §3 impact bullet:** The report claims *"10 wakeups/s per running kernel ... 11 kernels on a typical desktop: about 110/s"*, yet `platform/evidence/kfence-ab.txt` shows `toggle_allocation_gate/s` only dropped from **`9.60/s` (`9.62, 9.60, 9.57`) to `6.24/s` (`6.55, 5.92`)** — a reduction of **`3.36` workqueue runs/s** (`8.3` context switches/s; `17.0` timer IRQs/s across 2 vCPUs) — because other periodic timers (`meminfo-writer` at 10/s, `psi_avgs_work`, etc.) wake the vCPU anyway, firing the overdue deferrable timer which still wakes an unbound `kworker` on `system_unbound_wq`. In dom0 (which has >=10 Hz activity even after Patch 1 from `xen_vbd_size_poll`, `qmemmand`, `virtxend`), `toggle_allocation_gate` will still run near ~8–9.6/s unless those 10 Hz timers are also slowed.
  2. **Deployment scope:** Setting `CONFIG_KFENCE_DEFERRABLE=y` in `qubes-linux-kernel` `config-qubes` covers dom0 and Qubes-packaged VM kernels, whereas VMs booting their own in-VM distro kernels (`grub2-xen-pvh`) will only get it if their distro sets it or via `kernelopts`.

---

### Finding 4: Stubdomain QEMU 30 ms idle VGA refresh (`platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch`)

**Verdict: `CONFIRMED-WITH-CORRECTIONS`**

- **QEMU display refresh & Windows/HVM GUI reconnect analysis:**
  - Verified `qubes-core-admin/templates/libvirt/xen.xml:231-247`, `qubes-vmm-xen/1012-libxl-add-qubes-gui-graphics.patch`, and `qubesadmin/tools/qvm_start_daemon.py:778-800`: every HVM qube with `video-model != none` starts stubdom QEMU with `-display qubes-gui,...`, while `qubes-guid` only connects to the stubdomain when `gui-emulated` is enabled, `gui` feature is absent (e.g., Windows HVM without Qubes Windows Tools / installer ISO), or `vm.debug` is true. Thus `sys-net-dm` and `sys-usb-dm` have no viewer connected by default.
  - Verified in QEMU `ui/console.c:99-144, 631-662` (`v11.1.3` and `v9.0.2`) and `qubes-vmm-xen-stubdom-linux/Makefile.stubdom:210-289`: all other UI backends (`vnc`, `sdl`, `gtk`, `spice`, `curses`) are compiled out, so `qs->dcl` is the sole `DisplayChangeListener`. Because `.dpy_refresh = qubesgui_pv_refresh` is non-NULL and `dcl.update_interval` is left `0`, `gui_update()` defaults to `GUI_REFRESH_INTERVAL_DEFAULT = 30 ms` (`33.3/s`), scanning VGA VRAM via `vga_update_display()` while `qubesgui_pv_update()` (`qubes-gui.c:423-424`) discards every damage rectangle when `!qs->init_done`.
  - Setting `GUI_REFRESH_INTERVAL_IDLE` (`3000 ms`, the maximum `gui_update()` allows due to `uint64_t interval = GUI_REFRESH_INTERVAL_IDLE;` at `ui/console.c:101`) reduces idle stubdom display polling by **99%** (`33.3/s -> 0.33/s`, saving `~33` wakeups/s per headless HVM stubdomain).
  - **Immediate restore to 30 ms for HVM GUI qubes (e.g. Windows):** Verified in `ui/console.c:653-662` (`v11.1.3`) and `v9.0.2`: when `qubesgui_init_connection()` finishes the vchan handshake (`init_done = 1`) and lowers `interval` from `3000` to `30`, `!ds->refreshing && ds->update_interval (3000) > 30` is true (or on sub-tick early connect `ds->update_interval == 0` while `ds->gui_timer` is already armed for `now`), so `timer_mod(ds->gui_timer, ds->last_update + 30)` schedules `gui_update()` immediately (on the very next main-loop turn whenever >=30 ms elapsed since `last_update`).
- **Critical Correction — Wrong Branch / QEMU Version for Qubes OS 4.3 (`release4.3` vs `main`):**
  - `platform.md` took its version (`QEMU 11.1.3`) and patch base (`qubes-gui-agent-xen-hvm-stubdom` @ `9c7c030`) from `qubes-vmm-xen-stubdom-linux` `main` (**Qubes R4.4**).
  - In **Qubes OS 4.3** (`QubesOS/qubes-vmm-xen-stubdom-linux` branch `release4.3`), `Makefile.vars` specifies **`QEMU_VERSION := 9.0.2`** (`LINUX_VERSION := 6.6.44`) and submodule `qemu/gui-agent` points to **`397b35c35d0c63d4dc3329db148d16385e91d756`** (before commit `16379c6 "Update for QEMU 11"`).
  - Tested directly against R4.3's `397b35c35d0c`:
    1. `git apply --check platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch` **fails**:
       `error: patch failed: gui-agent-qemu/qubes-gui.c:614`
    2. Even if rebased onto `397b35c35d0c`, **`qemu_console_listener_set_refresh()` does not exist in QEMU `9.0.2`** — in QEMU `9.0.2` (`include/ui/console.h:328`), the API is **`update_displaychangelistener(&qs->dcl, interval)`**!
  - Therefore, Qubes R4.3 needs a separate R4.3 patch against `397b35c35d0c` calling `update_displaychangelistener()`, while the existing patch targets R4.4 (`main`). Neither patch has been compile-tested in a stubdomain build.
  - *Optional polish:* Calling `qemu_console_hw_update(qs->dcl.con)` (R4.4) / `graphic_hw_update(qs->dcl.con)` (R4.3) inside `qubesgui_init_connection()` right before `qubes_create_window()` avoids sending a stale pre-modeset `MSG_WINDOW_DUMP` followed 1 ms later by a resize `MSG_WINDOW_DUMP` if the guest changed VGA resolution during the 3 s idle window before `qubes-guid` connected.

---

### Finding 5: `vm.compaction_proactiveness = 0` in PV dom0

**Verdict: `DOWNGRADED`**

1. **Misattribution of `/proc/vmstat` counters (`mm/compaction.c` `v6.18.64`):**
   - `platform.md` §5 cites `compact_daemon_wake 568` and `compact_daemon_migrate_scanned 2,244,999` as evidence of wasted proactive compaction work in PV dom0.
   - In `mm/compaction.c:3085`, `count_compact_event(KCOMPACTD_WAKE)` (`compact_daemon_wake`) is called **only inside `kcompactd_do_work()`** — which runs **only** when `kcompactd_work_requested(pgdat)` is true (`pgdat->kcompactd_max_order > 0`, triggered by **on-demand `wakeup_kcompactd()` from high-order allocation slowpaths**!). Proactive compaction (`compact_node(pgdat, true)` at `:3223`) **never increments `compact_daemon_wake`**.
   - Meanwhile, `KCOMPACTD_MIGRATE_SCANNED` (`compact_daemon_migrate_scanned`) is incremented by **both** on-demand `kcompactd_do_work()` (`:3127`) and proactive `compact_node(pgdat, true)` (`:2928`). Thus `compact_daemon_wake 568` actually proves that dom0 experienced **568 on-demand high-order allocation compaction wakeups**, and `2,244,999` scanned pages cannot be attributed to proactive compaction!
   - Furthermore, at `proactiveness = 20`, `should_proactive_compact_node()` (`:2245-2263`) returns `false` whenever `fragmentation_score_node(pgdat) <= 90` (a cheap read of zone `free_area[]` counters — zero page scanning), and if `compact_node(pgdat, true)` ever runs without reducing the score, `:3229-3231` backs the timeout off to `500 ms << 6 = 32 s` (`0.03/s`). Observing a steady `1.96–2.0/s` wakeup rate indicates `kcompactd0` was merely checking `free_area` watermarks and going right back to sleep.

2. **Overlooked high-order consumers & GPU/Xorg downside on real hardware:**
   - Although PV dom0 disables `X86_FEATURE_PSE` and therefore lacks 2 MiB THP (`has_transparent_hugepage() == false`), a real-hardware Qubes dom0 (capped at `dom0_mem=max:4096M`) drives the **physical GPU (`amdgpu`, `xe`, `i915`, `nouveau`) and Xorg/xfwm4/`qubes-guid` compositing**, unlike the headless nested AWS lab VM:
     - **TTM GPU buffer pools (`drivers/gpu/drm/ttm/ttm_pool.c:135-166`):** `ttm_pool_alloc_page()` allocates orders `9..1` (2 MiB down to 8 KiB) with `__GFP_NOMEMALLOC | __GFP_NORETRY | __GFP_NOWARN` (skipping synchronous direct compaction for costly orders!) and, under `xen_swiotlb` (`pool->use_dma_alloc = true`), passes `DMA_ATTR_FORCE_CONTIGUOUS` -> `xen_create_contiguous_region()` (`arch/x86/xen/mmu_pv.c:2361`). When dom0's 4 GiB RAM fragments, order 9..1 TTM allocations fail immediately and fall back to order-0 (4 KiB) pages, multiplying DMA and PV write-combining (`set_memory_wc`) hypercalls by up to 512x.
     - **Other dom0 high-order allocations:** Mandatory `dma_alloc_coherent()` allocations by dom0 drivers, multi-order page-cache/shmem folios, SLUB order 1–3 slabs, and order-3 `page_frag` skb/netlink buffers must fall back to synchronous direct compaction in the caller thread (e.g. `Xorg`) when memory is fragmented, risking UI latency stalls.
   - Given a tiny benefit (`2.0` cheap wakeups/s vs ~700/s from `xen-blkback`) and unmeasured real-hardware GPU/Xorg latency/fragmentation trade-offs in a 4 GiB PV dom0, this recommendation is downgraded and should not be shipped by default without long-uptime real-hardware GPU/Xorg benchmarks.
