# Adversarial Verification Report — `platform` Round 2 (`gemini-r2`)

Verifier: `gemini/gemini-4-carbon` (`__AREA__ = platform`, `__TAG__ = gemini-r2`, Round 2)
Date: 2026-12-08
Report reviewed: `/srv/qubes-lab/runs/perf-broad-20261208/notes/platform.md` (Round 2)
Prior reviews cross-checked:
- `/srv/qubes-lab/runs/perf-broad-20261208/notes/verify-platform-gemini.md` (Round 1, Gemini)
- `/srv/qubes-lab/runs/perf-broad-20261208/notes/verify-platform-fable.md` (Round 1, Fable)
Patches reviewed:
- `/srv/qubes-lab/runs/perf-broad-20261208/patches/platform-linux-xen-blkback-idle-wakeups-v2.patch` (commit `fd910e36f559`, against Linux `v6.18.64`)
- `/srv/qubes-lab/runs/perf-broad-20261208/patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh-release4.3.patch` (commit `dbb072fcfcce`, against `qubes-gui-agent-xen-hvm-stubdom` `397b35c` / QEMU `9.0.2`)
- `/srv/qubes-lab/runs/perf-broad-20261208/patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh.patch` (commit `90eaf07edb63`, against `qubes-gui-agent-xen-hvm-stubdom` `9c7c030` / QEMU `11.1.3`)

Scope constraint enforced: **no live lab VM tests executed**; verification performed via line-by-line source audit against single kernel (`v6.18.64`) and QEMU (`9.0.2` and `11.1.3`) files, `objdump -d -r` and `modinfo` inspection of compiled `platform/build/v2/{blkback.o,xen-blkback.ko}` (SHA-256 `9790033a139fcaf42fb06f16d66f94a3781e9ec7b90b2df5e3674e87a8a65445`), exhaustive algebraic boundary verification of the Linux timer-wheel `7/8` loop, `patch --dry-run` checks, and raw log audit of `platform/evidence/live-v2-two-qube-run{1,2}.log`.

---

## Executive Ship / No-Ship Verdict

| Deliverable | Verdict | Conditions Required Before Shipping / Upstream Submission |
|---|---|---|
| **`xen-blkback` v2 patch** (`platform-linux-xen-blkback-idle-wakeups-v2.patch`, `fd910e3`) | **CONDITIONAL SHIP (Code sound on 64-bit Qubes R4.3; all Round-1 High/Medium bugs fixed)** | **No code crash/UAF/late-unmap bugs remain on x86_64.** Before shipping in `qubes-linux-kernel` dom0 or posting to `xen-devel`: (1) test live with **dom0 itself** as backend (many rings + real hardware S3 suspend/resume via Qubes suspend scripts); (2) add `Signed-off-by:`; (3) for upstream 32-bit cleanliness, replace `HZ * pgrant_timeout` (`blkback.c:448`, and ideally `:178`) with `secs_to_jiffies(pgrant_timeout)` (clamped on 32-bit to `MAX_SCHEDULE_TIMEOUT`) and add `READ_ONCE(vbd->size)` at `blkback.c:682`. |
| **Stubdomain idle refresh — R4.3 (`release4.3`) & R4.4 (`main`)** (`...-idle-refresh-release4.3.patch`, `dbb072f`; `...-idle-refresh.patch`, `90eaf07`) | **CONDITIONAL SHIP (Source & QEMU 9.0.2 / 11.1.3 semantics verified; unbuilt in stubdom image)** | **Do not ship blindly from `-fsyntax-only`.** Must complete a real `qubes-vmm-xen-stubdom-linux` (`release4.3` and `main`) image build and run one live connect/disconnect/reconnect display test against an HVM qube using emulated GUI (`gui-emulated=1` / Windows HVM / `qvm-start-gui --force-stubdomain`). |
| **KFENCE deferrable timer** (`kfence.deferrable=1`) | **CONDITIONAL SHIP (Maintainer policy decision)** | Accurate as revised in Round 2. Ship only if Qubes kernel maintainers explicitly accept ~35% fewer idle heap-sampling ticks (and single-CPU timer deferral under mixed vCPU load); prefer `kfence.deferrable=1` boot option over `CONFIG_KFENCE_DEFERRABLE=y`. |
| **PV dom0 `vm.compaction_proactiveness = 0`** | **NO-SHIP** (matches Round-2 report) | Correctly withdrawn from recommendations in Round 2 ("Not recommended without real-hardware data"). |

---

## Summary Verdict Table per Finding in Round-2 `notes/platform.md`

| # | Finding in Round-2 `platform.md` | Round-2 Verdict | Verification Summary |
|---|---|---|---|
| 1 | `xen-blkback` ring threads wake ~10 times/s while idle; v2 dom0 kernel patch (`fd910e3`) | **CONFIRMED-WITH-CORRECTIONS** (minor upstream polish only) | All 4 Round-1 bugs from Fable and Gemini (publish-before-init NULL deref race, `jiffies` double-read underflow, +1/8 timer-wheel late grant expiry, ring-0-only resize kick, and sleeping-ring param updates) are **genuinely fixed** and verified in source, `blkback.o` disassembly, and `live-v2-two-qube-run{1,2}.log`. Two minor non-blocking edge cases noted for upstream `xen-devel` polish (§1.3, §1.6): 32-bit `HZ * pgrant_timeout` multiplication (`blkback.c:448`, `blkback.o+0x10b2`) and unmarked `vbd->size` read at `blkback.c:682`. |
| 2 | dom0 `"CAL"` IPIs (~455–557/s) are wake-up IPIs; ~62% wake `blkback` ring threads | **CONFIRMED** | Flawed Round-1 small-qube comparison withdrawn; Fable's direct dom0 ftrace attribution (`1522 / 2455 = 62.0%` of CAL interrupts from `ttwu_queue_wakelist` waking ring threads) is accurately reported. |
| 3 | KFENCE re-arms a non-deferrable 100 ms timer in every Qubes kernel (`kfence.deferrable=1`) | **CONFIRMED** | Round-1 overclaim and security framing fixed: standalone lab saving (`9.60 -> 6.24/s`, `-35%` due to other 10 Hz timers) and Kicksecure/`security-misc` hardening trade-off are stated accurately. |
| 4 | Stubdomain QEMU refreshes emulated VGA every 30 ms (`33.3/s`) with no viewer (`main` + `release4.3` patches) | **CONFIRMED** | Round-1 R4.3 breakage fixed by `patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh-release4.3.patch` (`update_displaychangelistener()` against QEMU `9.0.2`). QEMU 9.0.2 timer restore semantics and `-fsyntax-only` check verified; evidence tier ("neither variant was built into a stubdomain image or run") is stated honestly. |
| 5 | Proactive compaction in PV dom0 (`vm.compaction_proactiveness = 0`) | **CONFIRMED** (as non-recommendation) | Moved to "Not recommended without real-hardware data"; `/proc/vmstat` `compact_daemon_wake` / `compact_stall` counters and GPU/Xorg TTM high-order allocation risks are now explained accurately. |

---

## 1. Line-by-Line Audit of `platform-linux-xen-blkback-idle-wakeups-v2.patch` (`fd910e3`)

### 1.1 Publish-After-Init Completeness & `rings` / `nr_rings` Locking

Audited every reader and writer of `blkif->rings` and `blkif->nr_rings` across `blkback.c`, `xenbus.c`, and `common.h`:

1. **Initialization before publication (`xenbus.c:130-171`, `xen_blkif_alloc_rings()`):**
   - `rings = kcalloc(nr_rings, sizeof(struct xen_blkif_ring), GFP_KERNEL)` (`:136`) allocates zeroed memory outside locks.
   - The `for (r = 0; r < nr_rings; r++)` loop (`:140-156`) initializes every spinlock (`blk_ring_lock`, `pending_free_lock`), waitqueue (`wq`, `pending_free_wq`, `shutdown_wq`), list (`pending_free`, `persistent_purge_list`), work (`persistent_purge_work`), page cache (`free_pages`), `ring->blkif = blkif`, `ring->st_print = jiffies`, and `ring->active = true` on the local `rings` pointer **before** acquiring `write_lock(&blkif->rings_lock)` (`:163-168`).
   - Inside `write_lock(&blkif->rings_lock)`, `write_unlock(&blkif->rings_lock)` has release semantics, ensuring all prior ring initializations are visible to any CPU acquiring `read_lock(&blkif->rings_lock)`. The Round-1 NULL-pointer dereference window in `wake_up(&ring->wq)` is completely closed.

2. **Exhaustive audit of all `blkif->rings` / `blkif->nr_rings` sites:**
   - **Readers under `read_lock(&blkif->rings_lock)`:**
     - `VBD_SHOW_ALLRING` (`xenbus.c:411-422`, sysfs show): reads `ring->st_*` (zeroed by `kcalloc`). Safe.
     - `xen_blkif_kick_rings()` (`xenbus.c:512-520`, called by `xen_blkif_kick_all()` and `xen_vbd_size_poll()`): iterates `0 .. blkif->nr_rings - 1` and calls `xen_blkif_ring_kick(&blkif->rings[i])` (`WRITE_ONCE(ring->kicked, true); wake_up(&ring->wq);`). Safe even if called *before* `xen_update_blkif_status()` starts `ring->xenblkd` (`ring->wq` is initialized and empty) or *after* `kthread_stop()` in `xen_blkif_disconnect()` (`finish_wait()` has already unlinked the stack waitqueue entry under `ring->wq.lock`).
     - `reclaim_memory()` (`xenbus.c:964-986`, shrinker): checks `if (!be || !be->blkif) return;`, updates `blkif->buffer_squeeze_end` via `WRITE_ONCE()`, acquires `read_lock(&blkif->rings_lock)`, checks `READ_ONCE(ring->free_pages.num_pages)`, and kicks non-empty rings. Safe even when `connect_ring()` ran before `backend_changed()` (`vbd.bdev_file == NULL`, `free_pages.num_pages == 0`, `ring->wq` already initialized).
   - **Xenwatch / teardown writers and unlocked single-owner readers:**
     - `connect_ring()` (`xenbus.c:1218-1263`), `xen_update_blkif_status()` (`:84, 109-126`), and `frontend_changed()` (`:913-936`) all execute strictly on the single `xenwatch_thread` (serialized by `xenwatch_mutex`). `frontend_changed()` always runs `err = xen_blkif_disconnect(be->blkif)` (`:913`) and aborts if `err != 0` (`-EBUSY`) before calling `connect_ring(be)`.
     - `xen_blkbk_remove()` (`xenbus.c:623-646`) runs only after `xenbus_dev_remove()` calls `free_otherend_watch(dev)` (`xenbus_probe.c:348`, synchronously draining `frontend_changed`) and `unregister_xenbus_watch(&be->backend_watch)` (`xenbus.c:633`, synchronously draining `backend_changed`), and under `down(&dev->reclaim_sem)` (`xenbus_probe.c:306, 327, 351`), which excludes `reclaim_memory()` (`down_trylock(&xdev->reclaim_sem)` at `xenbus_probe_backend.c:267`).
     - `xen_blkif_disconnect()` (`xenbus.c:282-365`) stops all kthreads and drains caches *before* taking `write_lock(&blkif->rings_lock)` (`:354-360`) to set `blkif->rings = NULL; blkif->nr_rings = 0;` and only calls `kfree(rings)` (`:362`) *after* `write_unlock(&blkif->rings_lock)`. If `xen_blkif_disconnect()` returns `-EBUSY` (`:346-347`) because a bio is still in flight on some ring, `rings` is NOT freed, `ring->wq` on every ring remains initialized and empty, and final cleanup in `xen_blkif_deferred_free()` -> `xen_blkif_free()` runs only after the last bio drops `blkif->refcnt` to 0.

3. **Lock hierarchy & `fs_reclaim` lockdep safety:**
   - Nesting order is strictly acyclic across all paths:
     `param_lock(mod)` -> `xen_vbd_size_poll_lock` (mutex) -> `blkif->rings_lock` (`rwlock_t`) -> `ring->wq.lock` (`spin_lock_irqsave`), and `fs_reclaim` -> `dev->reclaim_sem` (trylock) -> `blkif->rings_lock` -> `ring->wq.lock`.
   - Neither `write_lock(&blkif->rings_lock)` (`xenbus.c:163-168, 354-360`) nor `ring->wq.lock` ever performs a memory allocation (`kcalloc` is at `:136` before `write_lock`; `kfree` is at `:362` after `write_unlock`), and `reclaim_memory()` never acquires `xen_vbd_size_poll_lock`. Zero lockdep/`fs_reclaim` inversion exists, and no hardirq/softirq handler touches `rings_lock`.

### 1.2 Round-1 `volatile jiffies` Double-Read Fix

- **FIXED.** In `blkback.c:619`, `xen_blkif_sleep_time()` snapshots `unsigned long now = jiffies;` once and uses `now` for `time_before(now, READ_ONCE(blkif->buffer_squeeze_end))` (`:626`), `!time_before(now, ring->pgnt_expires)` (`:635`), and `left = ring->pgnt_expires - now;` (`:645`).
- Verified in compiled `platform/build/v2/blkback.o` (`<xen_blkif_schedule>` inlined `xen_blkif_sleep_time` at `+0x2d32 .. +0x2de6`):
  ```asm
  2d32: 4c 8b 2d 00 00 00 00  mov  0x0(%rip),%r13   # R_X86_64_PC32 jiffies-0x4 (single load!)
  ...
  2dcc: 48 8b ab a8 00 00 00  mov  0xa8(%rbx),%rbp  # %rbp = ring->pgnt_expires
  2dd3: 49 39 ed              cmp  %rbp,%r13        # compare now (%r13) vs pgnt_expires (%rbp)
  2dd6: 0f 89 ee 01 00 00     jns  2fca             # if (long)(now - pgnt_expires) >= 0 -> return lru
  2ddc: 4c 29 ed              sub  %r13,%rbp        # left = pgnt_expires - now (reuses %r13!)
  2ddf: 48 89 e8              mov  %rbp,%rax
  2de2: 48 c1 e8 03           shr  $0x3,%rax        # left / 8
  2de6: 48 29 c5              sub  %rax,%rbp        # left - left / 8
  ```

### 1.3 `7/8` Sleep Loop: Wrap, Negative Values, `HZ`, and `persistent_grant_unused_seconds=0/huge`

1. **`jiffies` wraparound & negative `schedule_timeout()` impossibility:**
   - Execution reaches `left = ring->pgnt_expires - now` (`0x2ddc`) if and only if `time_before(now, ring->pgnt_expires)` is true, i.e. `(long)(now - ring->pgnt_expires) < 0`.
   - Modulo `2^64` (and `2^32` on 32-bit), `(long)(now - pgnt_expires) < 0` holds iff `now - pgnt_expires` has its MSB set (`[0x8000...0000UL, 0xffff...ffffUL]`), which implies `left = pgnt_expires - now = -(now - pgnt_expires)` lies strictly in `[1UL, (unsigned long)LONG_MAX + 1UL]` (`[1, 2^63]` on 64-bit). That holds identically across `INITIAL_JIFFIES` (`-300*HZ -> 0`) and `ULONG_MAX -> 0` wraparound.
   - At the lower bound `left in [1..7]`, `left / 8 == 0`, so `left - left / 8 == left >= 1` (never `0`, never busy-spins, and `< 63` jiffies always lands in Level 0 of the timer wheel with exact 1-jiffy granularity).
   - At the upper bound `left = 0x8000000000000000UL` (`2^63`), `left - left / 8 = 0x7000000000000000UL` (`7 * 2^60`), which is strictly `< LONG_MAX` (`0x7fffffffffffffffL`). Thus `wait_event_freezable_timeout()` can **never** pass a negative `long` to `schedule_timeout()`.

2. **Exact timer-wheel overshoot bound across all wheel levels and `HZ` (`100, 250, 300, 1000`):**
   - In Linux `kernel/time/timer.c`, `LVL_BITS = 6` (`LVL_SIZE = 64`) and `LVL_CLK_SHIFT = 3` (`LVL_CLK_DIV = 8`) are independent of `HZ` (only `LVL_DEPTH` varies between `8` at `HZ=100` and `9` at `HZ>100`).
   - For any wheel level `lvl >= 1` with `G = 8^(lvl-1)`, `LVL_START(lvl) = 63 * G` and bucket granularity is `LVL_GRAN(lvl) = 8 * G`. Although `8 / 63 = 0.12698... > 1/8`, `t_req = left - floor(left / 8)` enters level `lvl` (`t_req >= 63 * G`) only when `ceil(7 * left / 8) >= 63 * G`, i.e. `left >= 72 * G - 1`.
   - At `left = 72 * G - 1`, `t_req + LVL_GRAN(lvl) <= 63 * G + 8 * G = 71 * G <= 72 * G - 1 = left` for every `G >= 1` (tightest at `lvl = 1, G = 1, left = 71`: `t_req = 63`, `63 + 8 = 71 == left`, `over = 0`; for `lvl >= 2`, `over <= -(G - 1) <= -7` jiffies). Thus **no `7/8` wheel timeout can ever overshoot `ring->pgnt_expires` at any `HZ`**.
   - Live ftrace confirmation (`live-v2-two-qube-run1.log:111-118`): unused grants were unmapped at `end of burst 1 + 59.928..60.107 s` (Burst 1 lasted `115 ms`, so oldest grants expired at `+59.928 s`) and `4k reads + 59.989 / 60.004 s` (vs stock `+60.043 / +60.051 s` and v1 `+62.2 s`), with `12` wakeups/ring over 100 s vs stock `~960`.

3. **`persistent_grant_unused_seconds = 0` and runtime transitions:**
   - `blkback.c:631-632`: `if (!ring->persistent_gnt_c || !pgrant_timeout) return MAX_SCHEDULE_TIMEOUT;` sleeps indefinitely when `pgrant_timeout == 0` (after lines `627-628` ensure `persistent_gnt_c <= max_pgrants` and `!overflow_max_grants`).
   - Runtime transitions `60 -> 0` and `0 -> 10` both kick all rings via `xen_blkif_set_uint_param()`, clear `ring->pgnt_expires_valid = false` (`:698`), and rescan grants within `<= 100 ms`. Live test `P` (`live-v2-two-qube-run1.log:120-131`) confirmed lowering `60 -> 10` while rings slept unmapped grants at `last event + 9.764..10.081 s`.

4. **`persistent_grant_unused_seconds = huge` — minor 32-bit `HZ * pgrant_timeout` wrap (`blkback.c:448`):**
   - In `purge_persistent_gnt()` (`blkback.c:448`), v2 computes `ring->pgnt_expires = oldest + HZ * pgrant_timeout;` (mirroring stock `persistent_gnt_timeout()` at `:178`).
   - Because `HZ` is `int` (`1000`) and `pgrant_timeout` is `unsigned int`, `HZ * pgrant_timeout` is a **32-bit unsigned multiplication** (`blkback.o+0x10b2: imul $0x3e8, 0x0(%rip), %eax`), wrapping modulo `2^32` when `pgrant_timeout > UINT_MAX / HZ` (`4,294,967` s = `49.71` days at `HZ=1000`).
   - **On 64-bit Qubes OS (`x86_64`):** both `persistent_gnt_timeout()` (`blkback.o+0xeee`) and `ring->pgnt_expires` (`blkback.o+0x10b2`) wrap to the identical 32-bit value `W <= UINT_MAX << LONG_MAX` (`2^63 - 1`), so they remain mutually consistent (no spin, no negative timeout, no crash; even at `pgrant_timeout = 0x20000000` where `W == 0`, grants purge immediately as in stock and `persistent_gnt_c == 0` then sleeps `MAX_SCHEDULE_TIMEOUT`).
   - **On 32-bit kernels (`BITS_PER_LONG == 32`, relevant for upstream `xen-devel`):** for `pgrant_timeout` in `[2,147,484, 4,294,967]` s (`24.86..49.71` days at `HZ=1000`), `W` exceeds `LONG_MAX` (`0x7fffffff`). Stock `persistent_gnt_timeout()` uses unsigned `jiffies - last_used >= W` (`false`), whereas v2's `time_before(now, ring->pgnt_expires)` and `xen_blkif_pgnt_expired()` use signed `long` difference (`time_before == false`, `expired == true`), causing the ring to fall back to `100 ms` (`LRU_INTERVAL`) polling for the first ~24.8 days. Using `secs_to_jiffies(pgrant_timeout)` (clamped to `MAX_SCHEDULE_TIMEOUT` on 32-bit) avoids both.

### 1.4 Module-Parameter Write Hooks: Locking, Context, `modinfo`, and Teardown Races

- **Completeness of hooked parameters:** `max_buffer_pages`, `max_persistent_grants`, `persistent_grant_unused_seconds`, and `log_stats` (`blkback.c:99-135, 169-172`) are the complete set of runtime housekeeping parameters (`feature_persistent` and `max_queues` are connect-time only; `max_ring_page_order` is `0444`; `buffer_squeeze_duration_ms` only applies to future `reclaim_memory()` calls).
- **Context & locking:** Sysfs `param_attr_store()` (`kernel/params.c`) runs in user process context (`0644`, root-only write) under `param_lock(mk->mod)`, calls `xen_blkif_set_{u}int_param()` -> `xen_blkif_kick_all()`, which acquires `mutex_lock(&xen_vbd_size_poll_lock)` -> `read_lock(&blkif->rings_lock)` -> `wake_up(&ring->wq)`. Sleeping on `xen_vbd_size_poll_lock` is valid in sysfs `.store` process context.
- **No UAF against VBD/ring/module teardown:**
  - `xen_vbd_free()` (`xenbus.c:563-572`) unlinks `vbd->size_poll_node` under `mutex_lock(&xen_vbd_size_poll_lock)` *before* `fput(vbd->bdev_file)` and *before* `xen_blkif_free()` calls `kmem_cache_free(xen_blkif_cachep, blkif)` and `module_put(THIS_MODULE)` (`:367-377`).
  - `xen_blkif_disconnect()` (`:354-362`) clears `blkif->rings = NULL; blkif->nr_rings = 0;` under `write_lock(&blkif->rings_lock)` *before* `kfree(rings)`.
  - `rmmod xen_blkback` cannot enter `xen_blkif_fini()` until module refcount reaches 0 (all `xen_blkif` freed, so `xen_vbd_size_poll_list` is already empty), and `kernfs` drains active sysfs `.store` calls before module unload completes.
- **`modinfo` metadata check:** `diff -u` of `modinfo` output between `platform/build/orig/xen-blkback.ko` and `platform/build/v2/xen-blkback.ko` (excluding `filename`/`srcversion`) is **empty** — `parm:` and `parmtype:` entries match stock byte-for-byte.
- **Sub-100 ms `next_lru` interaction:** If a parameter is lowered `< 100 ms` after a previous `purge_persistent_gnt()` call (`now < ring->next_lru`), `blkback.c:698` sets `ring->pgnt_expires_valid = false`, which forces `xen_blkif_sleep_time()` (`:634`) to return `lru` (`100 ms`) so `purge_persistent_gnt()` runs as soon as `ring->next_lru` is reached (and `ring->persistent_gnt_c > max_pgrants` at `:628` likewise forces `lru` when `max_persistent_grants` is lowered).

### 1.5 Waking All Rings on Resize (`xen_blkif_kick_rings`)

- `xen_vbd_size_poll()` (`xenbus.c:533-552`) now calls `xen_blkif_kick_rings(blkif)`, waking all `0 .. nr_rings - 1` rings whenever `READ_ONCE(vbd->size) != vbd_sz(vbd)`. This fixes Round-1 Correction C (where a halted `-EACCES` or draining `rings[0]` prevented idle resize detection on multi-queue VBDs).
- **Side effect verified:** Because all `N` rings wake within microseconds and `xen_vbd_resize()` (`blkback.c:537-540`) emits two `pr_info()` lines *before* `WRITE_ONCE(vbd->size, new_size)`, all `N` rings routinely enter `xen_vbd_resize()` concurrently (100% of resizes in `live-v2-two-qube-run1.log:144-145` and `run2.log:21-41` logged `2` `VBD Resize` lines for `2` rings) and contend in `-EAGAIN` xenstore transaction retries (`:541-566`). Functionally harmless (`xen-blkfront` `blkif_set_capacity` is idempotent) and honestly noted in `platform.md` §1.4 item 5.

### 1.6 `READ_ONCE` / `WRITE_ONCE` & KCSAN Audit

- `vbd->size` has `WRITE_ONCE(vbd->size, new_size)` in `xen_vbd_resize()` (`blkback.c:540`) and `READ_ONCE(vbd->size)` in `xen_vbd_size_poll()` (`xenbus.c:539`), **but `blkback.c:682` still reads `if (unlikely(vbd->size != vbd_sz(vbd)))` without `READ_ONCE(vbd->size)`** (now executed concurrently by all `N` woken ring threads while one writes `vbd->size`).
- `blkif->buffer_squeeze_end` (`xenbus.c:974`, `blkback.c:626, 737`), `ring->kicked` (`blkback.c:595, 690, 695, 696`), and `ring->free_pages.num_pages` (`blkback.c:625`, `xenbus.c:982`) all use `READ_ONCE()`/`WRITE_ONCE()` properly, and `atomic_read_acquire(&ring->inflight)` (`blkback.c:623`) pairs properly with `atomic_dec_and_test(&ring->inflight)` (`:822`).
- Module parameters (`max_buffer_pages`, `max_pgrants`, `pgrant_timeout`, `log_stats`) use plain accesses as in standard kernel `module_param` code (cosmetic under KCSAN only; `wake_up(&ring->wq)` provides full spinlock/scheduler barriers for sleeping rings).

### 1.7 Freezer & S3 Suspend Semantics

- `blkback.o+0x303a` passes `state = 0x2001` (`TASK_INTERRUPTIBLE | TASK_FREEZABLE`) to `prepare_to_wait_event()` with no locks held, allowing `freeze_task()` (`kernel/freezer.c`) to freeze idle `MAX_SCHEDULE_TIMEOUT` ring threads in place.
- Live test (`live-v2-two-qube-run2.log:51-76`): `pm_test=freezer` froze idle rings in `0.000 s` (`rc=0`) and busy rings during 100 frontend `O_DIRECT` writes in `0.001 s` (`rc=0`, `errors=0`, max write latency `5.23 s` across the 5 s freeze).
- Pre-existing stock behavior on `-EACCES` (`wait_event_interruptible(ring->shutdown_wq, kthread_should_stop())` at `blkback.c:719-720`, non-freezable) is untouched and accurately noted in `platform.md` §1.8.

### 1.8 Malicious/Buggy Frontends & Dom0 Work / Mapped-Page Bounds

1. **Bogus ring index (`-EACCES`) & reconnect ring-count changes:**
   - If a malicious frontend corrupts `req_prod` on ring 0 (`-EACCES`), ring 0 halts on `shutdown_wq` (so kicks to `rings[0].wq` are no-ops) while healthy rings `1..N-1` still receive resize kicks. If *all* rings of a VBD are halted in `-EACCES` and dom0 resizes that LV, `xen_vbd_size_poll()` merely calls `wake_up()` on empty `ring->wq` heads every 100 ms (zero task wakeups, zero log spam, no extra delayed-work beyond the already-running 10 Hz poll).
   - Reconnects that change `multi-queue-num-queues` (`1 <-> 4`, etc.) go through `frontend_changed()` (`xenbus.c:913-928`): `xen_blkif_disconnect()` stops all old ring threads and unpublishes/frees the old `rings` array under `write_lock(&blkif->rings_lock)` (or aborts with `xenbus_dev_fatal(..., "pending I/O")` if `-EBUSY`) before `connect_ring()` allocates, initializes, and publishes the new `nr_rings` array.
   - Note on Run 1 vs Run 2 evidence (`live-v2-two-qube-run1.log:149-250`, `run2.log:18-96`): Run 1's step `S` unbound `vbd-51840` in the frontend (`xen-blkfront` does not set `.allow_rebind`, so `sysfs` `bind` left `/dev/xvdi` absent and `dd of=/dev/xvdi` created a regular file in `/dev`). `platform.md` §1.6 transparently documents this and Run 2 cleanly re-verified `S2` (`drivers_autoprobe=0` -> resize with `0` rings -> probe), `G1`, `G2`, `R`, and `H`.

2. **Can a qube cause MORE mapped pages in dom0 than stock? No.**
   - **Persistent grants:** Capped at `max_pgrants` (`1056`/ring); unused grants expire at `+0..1 ms` after `persistent_grant_unused_seconds` (vs stock `+0..103 ms`), never later.
   - **Free buffer pages (`ring->free_pages`, capped at `max_buffer_pages = 1024`/ring):** Even when `xen_blkbk_unmap_purged_grants()` returns pages to `ring->free_pages` asynchronously in a kworker, `gnttab_page_cache_put()` increments `ring->free_pages.num_pages` *before* `persistent_purge_work` clears `WORK_BUSY_RUNNING`. Because `xen_blkif_sleep_time()` checks `work_busy(&ring->persistent_purge_work) || READ_ONCE(ring->free_pages.num_pages) > max_buffer_pages` (`blkback.c:624-625`), no excess buffer pages can ever be stranded across an idle `MAX_SCHEDULE_TIMEOUT` sleep. Under dom0 memory pressure, `reclaim_memory()` kicks idle cached rings immediately rather than missing the 10 ms `buffer_squeeze_duration_ms` window 90% of the time as in stock.

3. **Can a qube cause MORE dom0 CPU work than stock? No new amplification vector.**
   - Checked staggered-grant expiry: if a frontend spaces `k <= 1056` persistent grants 1 jiffy apart and goes idle, `work_busy(&ring->persistent_purge_work)` normally keeps consecutive purges spaced by `LRU_INTERVAL` (`100 ms`, observed in `run1.log:111-114` at `+107 ms`). Even if `persistent_purge_work` completes before `xen_blkif_sleep_time()` runs — allowing `xen_blkif_pgnt_expired()` (`:731`) to trigger unbatched purges `< 100 ms` apart — total expiry wakeups are strictly bounded by `max_pgrants` (`1056`) per `60 s` (`<= 17.6/s` average, requiring prior I/O on every grant), whereas a frontend can already trigger thousands of wakeups/s directly via event-channel notifications.

---

## 2. Line-by-Line Audit of `platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh-release4.3.patch` (`dbb072f`) vs QEMU 9.0.2

Verified against `platform/src/r43/qubes-gui-397b35c.c`, `platform/src/r43/qemu-9.0.2/include/ui/console.h`, and `platform/src/r43/qemu-9.0.2/ui/console.c`:

1. **API & constant match in QEMU 9.0.2:**
   - `include/ui/console.h:46-47`: `#define GUI_REFRESH_INTERVAL_DEFAULT 30`, `#define GUI_REFRESH_INTERVAL_IDLE 3000`.
   - `include/ui/console.h:328-329`: `void update_displaychangelistener(DisplayChangeListener *dcl, uint64_t interval);`.
   - Patch applies cleanly (`patch --dry-run -p2` = `0`) to `qubes-gui.c` @ `397b35c` (`qubes-vmm-xen-stubdom-linux` `release4.3`, `Makefile.vars:1` `QEMU_VERSION := 9.0.2`) and passes `gcc -fsyntax-only -Wall -Wextra -Werror` against real QEMU 9.0.2 + generated QAPI headers (`stubgui-syntax-check.txt`).

2. **State-machine trace of QEMU 9.0.2 timer transitions (`ui/console.c:80-125, 708-737`):**
   - **Startup with no viewer (`qubes-gui.c:589-601`):**
     `register_displaychangelistener(&qs->dcl)` allocates zeroed `DisplayState` (`ds->update_interval = 0, ds->last_update = 0, ds->refreshing = false`) and calls `gui_setup_refresh(ds)`, arming `ds->gui_timer` for `now`. Immediately afterwards, `update_displaychangelistener(&qs->dcl, 3000)` sets `qs->dcl.update_interval = 3000` (`ds->update_interval` is `0`, not `> 3000`, leaving `gui_timer` armed for `now`). On the first main-loop iteration, `gui_update(ds)` runs once, reads `dcl->update_interval == 3000`, sets `ds->update_interval = 3000`, and arms `ds->gui_timer` for `last_update + 3000 ms` (`33.3/s -> 0.33/s`).
   - **Startup when a viewer is already waiting on vchan:**
     `qubesgui_pv_display_init()` immediately calls `qubesgui_init_connection(qs)` (`:601`). If `xconf` is already ready, `:647` calls `update_displaychangelistener(&qs->dcl, 30)`, restoring `qs->dcl.update_interval = 30` before the initial `gui_timer` (still armed for `now`) fires.
   - **Viewer connects after stubdomain has been idle at 3000 ms (`qubes-gui.c:644-647`):**
     Called from `qubesgui_message_handler()` (vchan fd handler in the main loop, never inside `dpy_refresh()`, so `ds->refreshing == false`). `ds->update_interval` is `3000 > 30`, so `update_displaychangelistener(&qs->dcl, 30)` executes `timer_mod(ds->gui_timer, ds->last_update + 30)` (`ui/console.c:734-736`). Whenever `now >= ds->last_update + 30` (99% of idle connects), `ds->last_update + 30` is in the past and QEMU fires `gui_update()` on the very next main-loop turn (`0 ms` delay; otherwise within `<= 30 ms`), picking up any VGA surface/mode changes and dirty rectangles immediately since `qs->init_done` is already `1`.
   - **Viewer disconnects & later reconnects (`qubes-gui.c:453-458`):**
     On `!libvchan_is_open(qs->vchan)`, `qs->init_done = 0; qs->init_state = 0;` and `update_displaychangelistener(&qs->dcl, 3000)` sets `dcl->update_interval = 3000`. The next `gui_update()` tick transitions `ds->update_interval` back to `3000` (and even if a second viewer reconnects within `< 30 ms` before that tick, `update_displaychangelistener(&qs->dcl, 30)` restores `dcl->update_interval = 30` while `ds->gui_timer` is still armed at `<= 30 ms`).
   - **Security:** Confined entirely to the untrusted per-VM stubdomain QEMU process; dom0 `qubes-guid` protocol parsing and grant validation are untouched.
