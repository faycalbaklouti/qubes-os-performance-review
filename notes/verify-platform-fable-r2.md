# Adversarial verification, round 2, of `notes/platform.md` (blkback v2, stubdomain variants)

Verifier: anthropic/claude-fable-5-2 (subagent, tag `fable-r2`). Date: 2026-12-08, 04:10-04:50 UTC.
Under review: round-2 changelog of `notes/platform.md`; patch
`patches/platform-linux-xen-blkback-idle-wakeups-v2.patch` (commit `fd910e3`, tag `blkback-idle-v2`);
`patches/platform-qubes-gui-agent-xen-hvm-stubdom-idle-refresh{,-release4.3}.patch`;
evidence `platform/evidence/live-v2-two-qube-run{1,2}.log`.

All paths are relative to `aws:/srv/qubes-lab/runs/perf-broad-20261208/`. My scripts and the raw log are in
`verify-platform-fable-r2/` (`orchestrate-r2.sh`, `ufront.py`, `watch.sh`, `orchestrate-r2-run.log`).

## What I did

* Checked that the patch file is exactly commit `fd910e3` (`git format-patch` md5 equal), that the sources
  in `platform/build/v2/` are that commit, and that the module I tested is that build
  (sha256 `9790033a...a65445`, printed inside the backend qube before loading).
* Read the v2 diff line by line against the full v2 sources (`platform/kpatch/drivers/block/xen-blkback/`)
  and against `kernel/time/timer.c`, `kernel/freezer.c`, `kernel/power/process.c` of the same tag.
* Re-checked the 7/8 sleep rule with my own model of the timer wheel (1,002,614 cases, not the author's script).
* **Ran one live test** (lab idle, dom0 load 0.06). Throwaway pair `pb-verify-pf1` (backend) and
  `pb-verify-pf2` (frontend), both removed afterwards (`pb-verify qubes left: 0`). All test data was in tmpfs.
  New in this run: a **hostile userspace frontend** (`ufront.py`, 300 lines of Python using
  `/dev/xen/xenbus`, `gntalloc` and `evtchn`, with the Linux `blkfront` unbound). It lets the frontend pick the
  ring count on every reconnect, choose which grant each request uses, send a bogus ring index, stop
  reading responses, and die without closing.
* Read both stubdomain patch variants against QEMU 9.0.2 `ui/console.c` and the GUI agent at `397b35c`.

Evidence tiers used: **source**, **model** (timer wheel arithmetic), **lab** (nested Qubes 4.3.2, a qube as
block backend, kernel 6.18.64-1.qubes.fc41). **Nothing here ran in a dom0 kernel, with real S3, or with more
than 2 rings per disk.**

## Verdict table

| # | Round-2 claim | Verdict | Main reason |
|---|---|---|---|
| 1 | v2 fixes the crash window: rings are published only after they are initialised | **CONFIRMED** (source; lab stress, no failure) | Every reader of `blkif->rings` / `nr_rings` checked (list in §1.1). 100 reconnect cycles with changing ring counts under 2.58 million parameter writes, 384 `drop_caches` and 134 resizes: 100/100 good, kernel log clean |
| 2 | 7/8 sleep rule: grants are unmapped "no later than before" | **CONFIRMED-WITH-CORRECTIONS** (model + lab) | The rule itself is right: never more than 1 jiffy late in 1,002,614 modelled cases. But "unmap as soon as the expiry is reached" only holds for the oldest batch. Later batches wait one more 100 ms interval, as stock does. Measured: a second batch 107-113 ms after the first (stock's scan period is about 104 ms) |
| 3 | Module parameter hooks are safe and take effect at once | **CONFIRMED-WITH-CORRECTIONS** (source + lab) | No use-after-free path found (mutex + rwlock cover teardown). One missing memory barrier can, in theory, lose a kick (§1.3). Not reproduced |
| 4 | Resize wakes all rings | **CONFIRMED** (lab: 58 resizes handled during the stress) | Side effects: every ring runs the resize (duplicate xenstore writes and log lines), and a disk whose thread cannot run is kicked 10 times/s for ever (cheap, §1.5) |
| 5 | `READ_ONCE`/`WRITE_ONCE`, single `jiffies` read, `time_after_eq` | **CONFIRMED** (source) | Gemini's bugs 2, 3 and 4 are fixed as described |
| 6 | Freezer: threads that sleep without a timeout can still be frozen | **CONFIRMED** for normal rings (their run 2). **New: fails for a ring halted by a bogus frontend, in stock and v2 alike** (§2) | Pre-existing kernel behaviour, now measured: the backend's freeze step fails after 20 s |
| 7 | "A qube cannot make the backend do more work or hold more mapped pages than stock" | **CONFIRMED-WITH-CORRECTIONS** | Mapped pages: confirmed (unmapped on time even when the frontend stops responding). Work: two small exceptions, both bounded (§1.4) |
| 8 | Hostile or broken frontend: bogus ring index, different ring count on reconnect, more rings than allowed, stops mid-I/O, dies without closing, killed mid-I/O | **PASS in the lab** (v2 behaves like stock in every case I could compare) | §3 |
| 9 | Stubdomain patch, release4.3 variant | **CONFIRMED by source**; still not built or run | `update_displaychangelistener()` in QEMU 9.0.2 does what the patch needs (§4) |
| 10 | KFENCE, CAL, compaction corrections | **CONFIRMED** | Arithmetic re-done; text now matches round-1 corrections (§5) |

**Ship verdict for blkback v2: NO-SHIP to user machines yet. OK to send as an RFC to the kernel/Xen
maintainers once the small fixes in §6 are in.** I found no blocking defect in v2. What blocks shipping is
missing test coverage, not a known bug (§6).

## 1. blkback v2, line by line

### 1.1 Publish-after-init: complete

`xen_blkif_alloc_rings()` (`xenbus.c:130-171`) now initialises every ring (locks, three wait queues, lists,
purge work, page cache, back pointer) and only then stores `rings`/`nr_rings` under `write_lock(&rings_lock)`.

Every reader of `blkif->rings` and `blkif->nr_rings` in the v2 tree (`grep` over `*.c *.h`):

| Reader | Where | Context | Protection | OK? |
|---|---|---|---|---|
| `xen_update_blkif_status()` | `xenbus.c:84,109-124` | xenwatch | Same thread as connect; no lock needed | yes |
| `xen_blkif_disconnect()` loop and free | `xenbus.c:289-362` | xenwatch, `rmmod`/unbind, or the deferred-free worker | Loop unlocked (only one teardown path can run: the watches are unregistered before `remove`, and the deferred free runs after the last reference is gone); free under `write_lock` | yes |
| sysfs statistics | `xenbus.c:411-422` | any process | `read_lock`; reads counters only | yes |
| `xen_blkif_kick_rings()` (size poll, parameter hook) | `xenbus.c:512-520` | worker, or the process writing the parameter | `read_lock`; touches `ring->kicked` and `ring->wq` only, both valid before publish | yes |
| `reclaim_memory()` | `xenbus.c:964-986` | shrinker (any allocating task) | `read_lock`; plus `reclaim_sem` in the xenbus core keeps it away from probe/remove | yes |
| `connect_ring()` / `read_per_ring_refs()` | `xenbus.c:1222-1255` | xenwatch | Same thread as alloc | yes |

Nothing in `blkback.c` reads the array. The ring threads use their own `ring` pointer and never take
`rings_lock`, so there is no lock-order problem with the wake-ups done under the read lock.

One wording correction for `platform.md` §1.4 item 4: "connect and disconnect run in the same xenwatch
thread" is not exact. `xen_blkif_disconnect()` also runs from the deferred-free worker
(`xen_blkif_deferred_free`, `xenbus.c:47`) and from `rmmod`/unbind. The conclusion still holds, for the
reasons in the table.

Lifetime of the new global list: a VBD is added at the end of `xen_vbd_create()` (`xenbus.c:616`) and
removed first thing in `xen_vbd_free()` (`:563-567`), both under `xen_vbd_size_poll_lock`. The size poll and
`xen_blkif_kick_all()` walk the list under the same mutex, so the `xen_blkif` cannot be freed under them.
`list_del_init()` makes the double `xen_vbd_free()` in the sysfs error path safe. The module cannot be
unloaded while any `xen_blkif` exists (`__module_get` in `xen_blkif_alloc`), so the list is empty when
`cancel_delayed_work_sync()` runs (`:1288`). Lock order is always parameter lock -> poll mutex ->
`rings_lock` -> wait-queue lock; nothing takes them the other way round, and nothing allocates memory while
holding `rings_lock` (so the shrinker cannot recurse into it).

**Lab stress (V2 in my log).** While the frontend did 100 reconnect cycles with 1, 2, 1, 2 and 4 rings
(4 is more than the backend allows and must be refused), the backend qube ran three loops for 45 s:
parameter writes (each calls `xen_blkif_kick_all`), `drop_caches` (calls `reclaim_memory`), and
`truncate` + `losetup -c` (makes the size poll kick rings).

```
CYCLE RESULT: 100 cycles, good=100 bad=0, slowest connect 0.179s
100 cycles took 14.8 s (stress runs for 45 s)
parameter writes: 2580298
drop_caches: 384
resizes: 134
'VBD Resize' lines logged during the stress: 58; backing file now 198 MiB (sparse, tmpfs)
--- backend kernel log, problem lines so far (after-V2):   (only the kfence boot line and the unsigned-module line)
```

Limit: the Qubes kernel has no KASAN (`config-base:11803`), only KFENCE sampling. A clean log is good
evidence against the v1 NULL dereference (which would crash at once) but weak evidence against rare
use-after-free. The source argument above is what carries that.

### 1.2 The 7/8 sleep loop and the expiry time

* **No early or late surprise in the arithmetic.** `xen_blkif_sleep_time()` (`blkback.c:615-647`) reads
  `jiffies` once, returns the 100 ms interval when the expiry is unknown or already reached, and otherwise
  `left - left/8` with `left >= 1`. No negative value can reach `schedule_timeout()`.
* **My own model** of `calc_wheel_index()`/`calc_index()` (`kernel/time/timer.c`): 1,002,614 cases (all
  `left` from 1 to 1199 at 586 clock phases, plus 300,000 random values up to 4x10^9 jiffies). Result:
  **never more than 1 jiffy after the expiry; at most 11 wake-ups per expiry**; 4-5 wake-ups for 10 s and
  60 s timeouts, 7-9 for 24 h. This agrees with the author's model.
* **HZ.** Everything is in jiffies; with HZ=100 the 100 ms interval is 10 jiffies and the rule still works.
  Qubes uses HZ=1000 (`config-base:535`).
* **Overflow.** `oldest + HZ * pgrant_timeout` (`:448`) multiplies in 32 bits, exactly like the existing
  `persistent_gnt_timeout()` (`:175-179`). A timeout above 4,294,967 s wraps in both, the same way. No new
  behaviour. On a 32-bit kernel a product of 2^31 or more makes the expiry look "already reached", and the
  ring falls back to the stock 100 ms polling. Harmless.
* **`persistent_grant_unused_seconds=0`** (never unmap). The ring sleeps with no timeout (`:631`). Correct.
  One inefficiency: `purge_persistent_gnt()` still sets `pgnt_expires_valid` with an expiry that is already
  in the past, so `xen_blkif_pgnt_expired()` (`:731`) is true and the tree is walked again on the next
  loop pass instead of at most every 100 ms. It stops after one extra walk whenever a request is in flight
  (`in_use` clears the flag), so the cost is about one extra walk of up to 1056 nodes per request burst.
  Fix: do not set the flag when `pgrant_timeout` is 0.
* **Negative parameter values** (`max_buffer_pages=-1`, `max_persistent_grants=-1`): the new comparisons
  convert to unsigned exactly as the existing code does. Same behaviour as stock.
* **Stale expiry.** `pgnt_expires` can only be too early, never too late: `last_used` only moves forward, new
  grants are newer, and only the ring thread adds grants. A too-early wake-up finds nothing expired and
  recomputes. When a grant was in use during the scan, the flag stays false and the ring polls every 100 ms
  as before.

**Correction to the claim "unmap as soon as the expiry is reached".** That is true for the oldest batch only.
After a purge that found something, the unmap work is pending, `work_busy()` makes the ring sleep the normal
100 ms, and grants that expire in that window wait for the next pass. This is the same bound as stock
(one 100 ms interval after expiry), not a better one. Measured (timeout set to 10 s):

```
[S1-stock] unmap work at ... = last event + 9.569 s ... 9.671 ... 9.776 ... 9.879 ... 9.984 ... 10.088 s   (6 runs)
[V4-v2]    unmap work at ... = last event + 9.529 s, 9.538, 9.646, 9.751, 9.855, 9.960, 10.063 s           (7 runs)
[V5-v2-stall] unmap work at ... = last event + 10.001 s, 10.004, 10.006, 10.113, 10.117 s
```

In V5 all grants were last used within a few ms, yet a second batch per ring was unmapped 107-113 ms after
the first. So the honest wording is: **"unused grants are unmapped within one 100 ms interval of their
expiry, as before"**. The model line "v2: at most 1 ms late" in §1.4 describes a single expiry, not this
case. `pg: 0/1056` after each test confirms that nothing stayed mapped.

### 1.3 Module parameter hooks

* Context: the sysfs write of root, holding the module's parameter lock, then the poll mutex, then each
  disk's `rings_lock` for reading. No sleeping under the rwlock. Also called at module load for
  `modprobe` options, when the list is empty.
* Race with teardown: none found. The disk cannot leave the list, and the ring array cannot be freed, while
  the hook holds the mutex and the read lock. Kicking a ring whose thread has stopped only sets a flag and
  wakes an empty wait queue.
* `modinfo` parameter names and types are identical for the stock and v2 modules (compared).
* **One real nit: a missing barrier.** The thread does `WRITE_ONCE(ring->kicked, false)` (`blkback.c:696`)
  and then reads the parameters, with no `smp_mb()` in between. The same function has exactly that barrier
  for `waiting_reqs` (`:713`, "clear flag *before* checking for work"). Without it, a second kick that
  arrives while the thread handles the first can be lost: the thread's "false" can land after the kicker's
  "true" while the thread has already read the old parameter value. The result would be a parameter change
  (for example a lower grant timeout) that one idle ring does not notice until its next wake-up.
  Source reasoning only; the window is tens of nanoseconds on x86 and I did not reproduce it. A kernel
  maintainer will ask for `smp_mb()` there, or for `xchg()`/`test_and_clear_bit()`.
  A lost resize kick heals itself (the poll kicks again 100 ms later).
* Lab: 2.58 million parameter writes while rings were created and destroyed, no problem. In their run 1,
  lowering the timeout to 10 s unmapped the grants 9.76-10.08 s after last use (log lines 143-149; I
  re-read the log, the table in §1.6 is right).

### 1.4 Can a qube now make the backend do more work, or hold more mapped pages?

**Mapped pages: no.** With a frontend that sends 32 writes and then never reads a response or sends an
event again (V5), the backend completed all 32, unmapped every persistent grant 10.0-10.12 s after the last
event, and then did nothing:

```
stall: backend produced responses: [16, 16] of 16 per ring (never consumed)
[V5-v2-stall] total ring-thread wake-ups in 19s: 23
... pg:    0/1056   (both rings)
after the frontend died: ... per-thread wakeups/s over 5.0s: 290.xvdi-0=0.00 290.xvdi-1=0.00
```

**Work: almost none more, with two bounded exceptions.**

1. *Purge runs closer together than 100 ms.* Stock never scans more often than every 100 ms. v2 also scans
   when the oldest grant expires. A frontend that uses its grants a few ms apart can therefore get an extra
   scan and an extra unmap call. Measured with 40 grants used 8 ms apart: **v2 7 unmap runs, stock 6**, and
   one v2 pair only 9 ms apart. In practice the pending unmap work puts the ring back on the 100 ms rhythm,
   but that is a side effect of `work_busy()`, not a designed limit. The frontend pays one request per
   extra scan, so there is no amplification worth the name. For the same test the ring threads woke
   **28 times with v2 against 143 with stock**. A clean fix is to never run the purge more often than
   every 100 ms (sleep to the later of the expiry and `next_lru`); the unmap bound stays what it is today.
2. *`persistent_grant_unused_seconds=0`*: the extra tree walk described in §1.2. Non-default setting.

Other new paths, checked:
* No frontend action reaches `xen_blkif_ring_kick()`. Kicks come from root (parameters), from the admin
  resizing the backing device, and from the kernel's shrinker.
* Shrinker kicks only go to rings with pooled pages; once the pool is empty they stop (their run 1: 10
  `reclaim_memory` calls, 2 kicks). With `buffer_squeeze_duration_ms=0` the pool is never emptied and each
  shrinker call would kick again; that needs root to set a pointless value.
* A ring a frontend keeps busy polls every 100 ms: that is stock behaviour.

### 1.5 Waking all rings on resize

Works (58 resizes picked up during the stress; their run 1 shows both rings woken). Two side effects:

* All rings see the size mismatch at the same moment and each runs `xen_vbd_resize()`: N xenstore
  transactions and N "VBD Resize" log lines per resize instead of usually one. Only an admin resize triggers
  it. A maintainer may prefer to do the resize in the poll work itself, or to guard it.
* If no thread can do the resize, the poll kicks for ever. Measured with the ring thread halted by a bogus
  frontend, after one resize: `size-poll runs=29 ring kicks=30` in 3 s, and no "VBD Resize" line. Each kick
  is a flag write and an empty wake-up, so the cost is negligible, but it never ends until the frontend
  reconnects. A frontend cannot cause the resize, so this is not a lever for a qube.

### 1.6 Freezer

* Normal case: confirmed by their run 2 (`rc=0`, "Freezing remaining freezable tasks completed (elapsed
  0.000 seconds)" with both rings asleep without a timeout, and 100 writes with 0 errors across a freeze).
* The second wait (`pending_free_wq`) is still not freezable and now inherits a possibly very long timeout.
  I checked that it cannot block with one: it only blocks when every request slot is in flight, and then the
  sleep time was already the 100 ms interval (`free_req()` runs before `inflight` is decremented,
  `blkback.c:809-822`).
* The halted-ring case is §2.

## 2. Side finding, pre-existing and unchanged by v2: a halted ring blocks the freezer

When a frontend publishes an impossible ring index, blkback logs "Frontend provided bogus ring requests ...
Halting ring processing" and the ring thread waits in
`wait_event_interruptible(ring->shutdown_wq, kthread_should_stop())` (`blkback.c:595-597` stock, `:719` v2;
same in v7.3.7 and mainline). That wait is not freezable, but the thread is (`set_freezable()`).

**Measured in the lab, stock 6.18.64 module, a throwaway qube as backend, `pm_test=freezer`:**

```
[   94.271642] xen-blkback: Frontend provided bogus ring requests (1002 - 2 = 1000). Halting ring processing on dev=700000
bash: line 3: echo: write error: Device or resource busy
FREEZER S2-stock: rc=1 elapsed=20.18s
[  121.629029] Freezing remaining freezable tasks failed after 20.004 seconds (1 tasks refusing to freeze, wq_busy=0):
[  121.630945] task:290.xvdi-0      state:S ...
[  121.634437]  xen_blkif_schedule+0x3a5/0x5c0 [xen_blkback]
```

v2 gives the same result (`FREEZER V6-v2: rc=1 elapsed=20.12s`, `xen_blkif_schedule+0x4a4/0x730`). So v2 does
not make this better or worse.

What this does and does not show:
* Shown: with root in the frontend qube (userspace only, no kernel module; `blkfront` unbound from the
  extra test disk), the **backend qube's** "freeze tasks" step (`echo freeze > /sys/power/state` with
  `pm_test=freezer`) fails and its suspend attempt returns `EBUSY`, until the frontend reconnects or goes away.
* **Not shown: any effect on dom0 or on real suspend.** I did not test dom0 as the backend (not allowed in the
  shared lab) or a real S3 with the Qubes suspend scripts. The code is the same in dom0, so the question
  "can a qube stop the host from suspending?" is open and worth a proper test on a private machine.
  **No security impact demonstrated.**
* Likely fix (not written, not tested): make that wait freezable. It is a separate one-line kernel patch and
  should not be folded into the idle-wakeup patch.
* I found no upstream report of it (one web search; mainline source still has the plain wait).

`platform.md` §1.8 already lists this as "source only, no impact demonstrated". It can now say: reproduced
with a qube as backend and `pm_test=freezer`, stock and v2.

## 3. My live run: pass/fail

Backend `pb-verify-pf1`, frontend `pb-verify-pf2`, 64 MiB tmpfs loop device, 2 vCPUs each, backend
`max_queues=2`, unused-grant timeout set to 10 s to keep the run short. Log:
`verify-platform-fable-r2/orchestrate-r2-run.log`.

| Step | What | Result |
|---|---|---|
| S1 | Stock, 40 grants used 8 ms apart | 6 unmap runs, 143 ring wake-ups in 18 s, `pg: 0/1056` |
| S2 | Stock, bogus ring index, then freezer | Ring halted; **freeze fails after 20 s** (§2); reconnect with 2 rings + verified I/O OK |
| V1 | v2, normal Linux frontend | 2 x 16 MiB verified (`ok=2 bad=0`); idle 30 s: **0.00 + 0.00 wake-ups/s** — PASS |
| V2 | v2, 100 reconnects with 1/2/1/2/4 rings under kick, reclaim and resize stress | **100/100**, 20 over-limit requests refused, log clean — PASS |
| V3 | v2, reconnect with 2 rings, I/O, 25 s idle, I/O | Unmap at +10.06 to +10.17 s; **23 wake-ups in 31 s** (some caused by my own `log_stats` probe); I/O after the idle period OK — PASS |
| V4 | v2, 40 grants used 8 ms apart | 7 unmap runs, 28 wake-ups in 18 s, `pg: 0/1056` — PASS (see §1.4) |
| V5 | v2, frontend stops responding mid-I/O, then dies without closing | All 32 writes completed, grants unmapped at +10.0 to +10.12 s, then 0 wake-ups — PASS |
| V6 | v2, new frontend takes over the dead connection with 1 ring (was 2), then bogus ring index, freezer, parameter write and resize while halted, reconnect with 2 rings | Take-over OK; ring halted; freeze fails exactly as stock; no crash from kicks on the halted ring; reconnect + verified I/O OK — PASS (same as stock) |
| V7 | v2, flood on 2 rings (71 + 81 wake-ups/s), frontend qube killed mid-I/O | Threads gone, 0 backend devices left, size poll stops (0 runs in 5 s), **`rmmod` OK**, kernel log clean — PASS |

Reconnect with a different number of rings: covered by V2 (100 times), V6 (2 -> 1 -> 2) and the
Linux-frontend-to-userspace-frontend hand-over after V1.

Limits of this run: 2 rings per disk, one disk, a qube kernel as backend, about 6 minutes, no KASAN, lab
only. The userspace frontend sends well-formed requests; I did not fuzz request contents (that code is
untouched by v2).

## 4. Stubdomain patches

* Both patch files are exactly the commits in `platform/stubgui` (`90eaf07`) and `platform/stubgui-r43`
  (`dbb072f`); the release4.3 base file is byte-identical to the GUI agent at `397b35c`.
* release4.3 variant against QEMU 9.0.2 `ui/console.c`:
  * `update_displaychangelistener()` (`:728-737`) stores the interval and re-arms the timer only when the
    new one is shorter. Right after `register_displaychangelistener()` the timer exists
    (`gui_setup_refresh`, `:106-124`) and fires once at once; `gui_update()` (`:80-104`) then picks the
    smallest interval of all listeners, which is 3000 ms because this is the only listener in the stubdomain.
  * On connect (`init_done = 1`) the 30 ms interval is shorter than 3000, so the timer is re-armed
    immediately. On disconnect the next tick (within 30 ms) switches back to 3000 ms.
  * The three call sites are the same as in the `main` variant I reviewed in round 1.
* Verdict: **logic confirmed by source for both variants. Still not built into a stubdomain, never run.**
  The "syntax-level compile check" is honestly labelled. Before proposing it upstream: build it, and test an
  HVM qube that uses the emulated display (Windows or `gui-emulated`), including connect, disconnect and
  reconnect of the viewer.

## 5. Other round-2 corrections

* KFENCE: mean of 6.55 and 5.92 is 6.24; (9.60 - 6.24) / 9.60 = 35 %; timer interrupts 82.2 -> 65.3/s. The
  text now presents it as a maintainer trade-off. Confirmed.
* CAL: 1522 / 2455 = 62 %. Confirmed (my round-1 measurement, correctly quoted).
* Compaction: moved to "not recommended without real-hardware data". Agreed.
* §1.6 table against the two logs: idle 0.00/s, 224 MiB `ok=8 bad=0`, unmap at 59.93-60.11 s, 9.76/9.87 s
  after lowering the timeout, 2 kicks for 10 `reclaim_memory` calls, both rings woken on resize, freezer
  `rc=0`, `rmmod` OK. All match. The note that run 1's later steps were invalid (a regular file `/dev/xvdi`)
  and were redone in run 2 is accurate.

## 6. Ship / no-ship for blkback v2

**No-ship to users. Ready for an RFC to xen-devel and the Qubes kernel maintainers after the small fixes.**

Small fixes to make first (none changes the design):
1. Add the barrier after clearing `kicked` (or use `xchg()`), §1.3.
2. Do not mark the expiry valid when `persistent_grant_unused_seconds` is 0, §1.2.
3. Do not purge more often than every 100 ms (sleep to the later of the expiry and `next_lru`), §1.4. Then
   "never more work than stock" holds by construction instead of by a side effect.
4. Commit message: replace "purge as soon as the expiry is reached" with the real bound (within one
   100 ms interval of the expiry, as before), §1.2.
5. Optional: one ring (or the poll work) does the resize instead of all rings, §1.5.
6. Add a `Signed-off-by`.

Conditions before it goes into a Qubes dom0 kernel:
1. **dom0 as the backend** on a private test machine: normal qube start/stop, disposables, HVM qubes with
   stubdomains (pvgrub and stubdomain hand-overs reconnect with a different ring count), `qvm-volume resize`
   on a running qube, `qvm-block attach/detach`.
2. **Real S3 suspend and resume** with the Qubes suspend scripts, idle and under disk I/O. Only
   `pm_test=freezer` in a qube was run so far.
3. **Many rings**: at least 70-80 (a normal desktop), with 4-vCPU qubes (4 queues per disk), and a parameter
   write and a resize while all are idle.
4. **Memory pressure in a loaded dom0** (the shrinker now wakes rings).
5. A debug kernel run (KASAN, lockdep, `CONFIG_DEBUG_ATOMIC_SLEEP`) of the reconnect stress. My stress run
   had only KFENCE sampling.
6. Build and run on the other kernels Qubes ships (7.3.x `kernel-latest`). Only 6.18.64 was compiled and
   run; `git apply --check` is not a build.
7. Real-hardware numbers for the benefit (wake-ups and package C-state residency in dom0). The lab can only
   count wake-ups.
8. Separately, decide what to do about §2 (the halted ring and the freezer); test it on a private dom0
   first.

## 7. Clean-up

* Throwaway qubes `pb-verify-pf1` and `pb-verify-pf2` removed (`pb-verify qubes left: 0`); the other
  session's `pb-gui-1` was not touched.
* dom0 `/tmp/pb-verify-r2/` removed (only the files I created, by name).
* Nothing was installed anywhere. The backend qube's stock module was restored before removal.
