# Adversarial verification, round 3, of `notes/platform.md` (blkback v3 delta, halted-ring freezer patch)

Verifier: anthropic/claude-fable-5-2 (subagent, tag `fable-r3`). Date: 2026-12-08.
Under review:
* `patches/platform-linux-xen-blkback-idle-wakeups-v3.patch` (commit `e0c6a95`, tag `blkback-idle-v3`),
  as a delta against tag `blkback-idle-v2`;
* `patches/platform-linux-xen-blkback-halted-ring-freezable.patch` (commit `0bf1c42`);
* the round-3 changelog and §1.4, §1.6-§1.9 of `notes/platform.md`;
* the live log `platform/evidence/live-v3-two-qube.log`.

All paths are relative to `aws:/srv/qubes-lab/runs/perf-broad-20261208/`. My files are in
`verify-platform-fable-r3/`. Line numbers are `blkback.c` at tag `blkback-idle-v3` unless stated.

## What I did, and the evidence tier of each part

* **Source review (main tier).** Read the v2 -> v3 diff line by line against the full v3 file, and against
  `kernel/time/timer.c`, `kernel/freezer.c`, `include/linux/wait.h`, `kernel/time/sleep_timeout.c`,
  `kernel/sched/core.c` and `tools/memory-model/litmus-tests/R+fencembonceonces.litmus` of v6.18.64
  (fetched from git.kernel.org into `verify-platform-fable-r3/src/`).
* **Identity checks.** Both patch files are byte-identical to `git format-patch` of their commits (md5
  `d0394451...` and `df4abe84...`). The v2 -> v3 diff touches only `blkback.c` (+42/-25). The sources in
  `platform/build/v3/` are the tagged commit (`cmp`), and the module hash there (`5b2f3750...`) is the one
  printed inside the backend qube in the live log.
* **Two small models of my own (model tier only, each run under `prlimit --as=4G`, a few MB and about one
  minute of CPU):**
  * `kick-barrier-model.py`: every interleaving of the kick and the thread on a store-buffer machine.
  * `sleep-model.py` and `sleep-model-breakdown.py`: the v3 sleep loop on the timer wheel, about 130,000
    cases, written from the kernel source and not from the author's script.
* **Nothing was run in the lab this round**, as instructed. I only compared the author's live log with the
  table in §1.6. My round-2 hostile-frontend tests ran against v2, not v3.

## Verdict table

| # | Item | Verdict | Tier | Main reason |
|---|---|---|---|---|
| 1 | Barrier after clearing `kicked` (`:714-715`) and barrier in `xen_blkif_ring_kick()` (`:605`) | **CONFIRMED** | source + model | It is the "R" pattern and it is paired correctly. Neither barrier is missing. The kicker's barrier is redundant on x86 only, which the report says |
| 2 | `persistent_grant_unused_seconds=0` | **CONFIRMED** | source | No expiry is recorded, the ring sleeps without polling, the extra tree walk I reported in round 2 is gone |
| 3a | Purge never more often than every 100 ms | **CONFIRMED-WITH-CORRECTIONS** | source + model | True as written. "As stock" is off by one jiffy: stock needs 101 jiffies between purges (`time_after`), v3 needs 100 (`time_after_eq`) |
| 3b | Idle sleep targets the later of the expiry and `next_lru`; unmap no later than stock's bound; no busy loop | **CONFIRMED-WITH-CORRECTIONS** | source + model + their one live run | No busy loop (every sleep is at least 1 jiffy, at most 14 wake-ups per expiry). Oldest batch: never later than stock (92 against 103 jiffies in my model). A later batch that expires while the unmap work is pending can be up to about 4 ms later than an idle stock ring (106-107 against 103 jiffies): timer-wheel rounding, not a design problem |
| 4a | `pgrant_timeout_jiffies()`: 64-bit multiply, `MAX_JIFFY_OFFSET` clamp | **CONFIRMED** | source | Cannot overflow; the clamp never triggers on 64-bit. It changes behaviour only for values above 4,294,967 s, where stock wrapped. Small nit: the parameter is still read twice |
| 4b | `MAX_JIFFY_OFFSET` cap of the "nothing can expire" sleep | **CONFIRMED** | source + model | On 64-bit the only effect is one timer per idle ring that fires after 12.0-12.2 days; the wait then goes back to sleep without running the loop. The 32-bit argument is right by source and is model-only, as the report says |
| 5 | `READ_ONCE(vbd->size)` (`:700`) | **CONFIRMED** | source | Pairs with `WRITE_ONCE` at `:550` and the reader in `xenbus.c:539`. An annotation; no behaviour change on x86-64 |
| 6 | Freezer patch: `wait_event_freezable()` in the `-EACCES` halt path | **CONFIRMED by source. NOT RUN** | source + their compile check | Freezing and thawing cannot end the wait and cannot let a frontend resume I/O. The halt is exactly as sticky as before. The post-fix test is still missing |
| 7 | §1.6 round-3 table against `live-v3-two-qube.log` | **CONFIRMED** | their lab log, re-read | Every number matches. One run, benign Linux frontend, a qube as backend |
| 8 | "Round-2 hostile-frontend runs are evidence for v2 only" (§1.6, §1.8 item 10) | **CONFIRMED** (honest) | - | v3 changed the kick, the purge gate and the sleep; those tests were not repeated |

**RFC readiness.** v3: **ready to send as an RFC**, once the human submitter adds a `Signed-off-by` and
fixes the trailer (§7). Still **no-ship to user machines**; the round-2 conditions stand. Freezer patch:
**correct, but do not send before its one missing test has run** (§6).

## 1. The two barriers

The thread (`:713-719`):

```c
if (READ_ONCE(ring->kicked)) {
        WRITE_ONCE(ring->kicked, false);
        smp_mb(); /* clear flag *before* reading what it signals */
        ring->pgnt_expires_valid = false;
        if (!ring->waiting_reqs)
                goto purge_gnt_list;
}
```

The kicker (`:603-608`), called after the parameter, `buffer_squeeze_end` or the device size was written:

```c
smp_mb(); /* store the reason for the kick *before* the flag */
WRITE_ONCE(ring->kicked, true);
wake_up(&ring->wq);
```

* **Shape.** Kicker: write the reason, barrier, write the flag. Thread: write the flag, barrier, read the
  reason. A kick is lost when the flag ends up false and the thread still read the old reason. That is
  exactly `R+fencembonceonces.litmus` (`exists (y=2 /\ 1:r0=0)`, result "Never"). Its header says: "Note
  that weakening either of the barriers would cause the resulting test to be allowed." The quote in the
  changelog is accurate.
* **All reads are after the barrier.** After the clear, the thread reads `pgrant_timeout` and `max_pgrants`
  in the purge, `buffer_squeeze_end` and `max_buffer_pages` in the shrink, `log_stats`, then `vbd->size` and
  every parameter again in `xen_blkif_sleep_time()` at the loop top. Nothing read before the clear is
  reused, except the remaining `timeout`, which only feeds the second wait (it cannot block there, see my
  round-2 §1.6).
* **All three kick sources store the reason first.** Parameters: `param_set_int()`/`param_set_uint()`, then
  `xen_blkif_kick_all()` (`:62-65`, `:77-80`). Memory pressure: `WRITE_ONCE(buffer_squeeze_end)`, then the
  kick (`xenbus.c:974-983`). Resize: the size is written by whoever resized the device; the poll reads it
  and then kicks (`xenbus.c:539-545`). That last one is a three-CPU variant; it is also safe with both
  barriers, and a lost resize kick is repeated 100 ms later anyway.
* **Not missing, not redundant.**
  * x86: stores leave a CPU in order, so the thread's barrier alone is enough. The kicker's barrier costs one
    locked instruction per kick and does nothing there. The callers also take a mutex and a read lock, which
    are full barriers on x86.
  * arm64: those lock operations are not full barriers, so the explicit `smp_mb()` in the kicker is needed.
* **My model** (`verify-platform-fable-r3/kick-barrier-model-output.txt`). "TSO" is x86. "PSO" only means
  "stores to different variables may reach memory out of order"; it is a stand-in for weakly ordered CPUs,
  not the arm64 model.

  ```
  TSO: mb in kicker=0 mb in thread=0 -> lost kick POSSIBLE (39 states)
  TSO: mb in kicker=0 mb in thread=1 -> lost kick impossible (36 states)
  TSO: mb in kicker=1 mb in thread=0 -> lost kick POSSIBLE (41 states)
  TSO: mb in kicker=1 mb in thread=1 -> lost kick impossible (37 states)
  PSO: mb in kicker=0 mb in thread=1 -> lost kick POSSIBLE (45 states)
  PSO: mb in kicker=1 mb in thread=1 -> lost kick impossible (37 states)
  ```

  Line 1 is v2 (the bug I reported in round 2). Line 2 is v3-rc1 (fine on x86). The last line is v3.
* **The wake-up itself** cannot be lost: `wake_up()` and `prepare_to_wait_event()` take the same wait-queue
  lock, and the flag is written before `wake_up()`.
* Not checked with `herd7` (not installed; I did not install anything). Nothing ran on arm64.
* Style only: `smp_store_mb(ring->kicked, false)` would say the same in one line.

## 2. Timeout 0 (`persistent_grant_unused_seconds=0`, "never unmap")

* `purge_persistent_gnt()` records an expiry only `if (!in_use && !scan_used && pgrant_timeout)` (`:457-460`).
* `xen_blkif_sleep_time()` returns the long sleep when `!ring->persistent_gnt_c || !pgrant_timeout`
  (`:639-640`), before it looks at the expiry.
* The purge gate no longer looks at the expiry at all (`:747-748`), so the extra tree walk per request burst
  that I reported in round 2 (§1.2) cannot happen.
* Changing the value while rings sleep:
  * 0 -> N: the kick clears `pgnt_expires_valid`; if the purge is not yet allowed, the ring sleeps 100 ms
    (`:642-643`), then scans and records the expiry.
  * N -> 0: the kick makes the ring take the long sleep. Even if that kick were lost, the ring would wake at
    the old expiry, find nothing to purge, record nothing and take the long sleep.
* The parameter is read twice in `:457-458` and in `persistent_gnt_timeout()` (`:187-188`). If an admin
  writes 0 exactly between the two reads, one scan can treat unused grants as expired, or record an expiry
  in the past. Both heal on the next pass. Stock has the same double read (`pgrant_timeout && ... HZ *
  pgrant_timeout`). Not new; a maintainer may ask for one snapshot.

## 3. Purge rate and the sleep target

### 3a. Purge rate

The gate is `time_after_eq(jiffies, ring->next_lru)` (`:748`), and `next_lru = jiffies + 100 ms` after each
purge. So two purges are never less than 100 ms apart. **Correction to "as stock":** stock uses the strict
`time_after()` (`blkback.c:606` in v6.18.64), so stock needs 101 jiffies. v3 allows 100. On a ring that
never sleeps this is 1 % more tree walks at HZ=1000 (10 % at HZ=100: 10 ticks against 11). The `_eq` is
needed: the thread now aims at `next_lru` exactly, and with the strict test a wake-up at exactly `next_lru`
would skip the purge and wait another 100 ms.

My model: minimum purge spacing 100 jiffies for v3, 104 for an idle stock ring (101 is the least the strict test allows).

### 3b. Sleep target, lateness, busy loop

Code (`:642-664`): no valid expiry -> 100 ms. Otherwise `target` = the later of `pgnt_expires` and `next_lru`;
if `now` has reached it -> 100 ms; otherwise sleep `left - left/8` with `left >= 1`.

* **No busy loop.** The shortest sleep is 1 jiffy and it happens once, at the end of an approach. Once the
  target is reached the purge runs (the target is never before `next_lru`) and sets `next_lru` 100 ms ahead.
  If the unmap work is pending the sleep is 100 ms. My model: 3-11 wake-ups per expiry for timeouts of 1 s
  to 600 s, 8-14 for 24 h, in about 130,000 cases; the loop guard (200 passes) never fired. Their live log
  agrees: 11 wake-ups per ring for two expiries, the two closest 5 ms apart (line 134 of the log).
* **Intermediate wake-ups do run the purge** (a tree walk that finds nothing), because `next_lru` is long
  past by then. That is 4-5 walks per expiry instead of 600 per minute. It is also why the bound is "within
  100 ms" and not "at once": a walk less than 100 ms before the expiry pushes `next_lru` past the expiry.
* **Lateness, my model** (`sleep-model-output.txt`, `sleep-model-breakdown-output.txt`; jiffies = ms):

  | Case | Stock, idle ring | v3 |
  |---|---|---|
  | Oldest batch of unused grants | max 103 | max 92 |
  | Later batch, unmap work of the first batch already finished | max 103 | max 100 |
  | Later batch, unmap work of the first batch still pending | max 103 | **max 106-107** |

  The last row is the correction. After a purge that found something, `work_busy()` is true (the work was
  queued a moment ago), so the thread sleeps a plain 100 jiffies from wherever it is. The timer wheel fires
  such a timeout 1 to 8 jiffies late. An idle stock ring is locked to the wheel's 8-jiffy grid (period
  exactly 104, hence 103). Stock has the same 101-108 jiffy period right after a request wakes it off the
  grid, so this is not a new worst case in general, only against a purely idle stock ring.
  **Honest wording: "within one 100 ms interval of expiry, plus the same timer rounding (up to 8 ms) that
  stock's 100 ms sleep has".** The table in §1.4 ("v3 max 96 ms") covers the single-batch case only.
* **Their live run** (lab, one run): unmap work 59.979/60.066 s and 60.043/60.049 s after last use, against
  59.955/60.072 and 60.006/60.021 for stock. Consistent with the model. All inside the bound.
* Not affected: a ring with requests in flight, a grant in use during the scan, or an over-full grant tree
  still polls every 100 ms (`:626-632`, `:642-643`, and `in_use` at `:457`), as in v2 and stock.

## 4. `pgrant_timeout_jiffies()` and `MAX_JIFFY_OFFSET`

### 4a. The helper (`:179-183`)

`min_t(u64, (u64)READ_ONCE(pgrant_timeout) * HZ, MAX_JIFFY_OFFSET)`.

* The product is at most 4,294,967,295 x 1000, far below 2^64. No overflow.
* `MAX_JIFFY_OFFSET` is `(LONG_MAX >> 1) - 1` (`include/linux/jiffies.h:334`): 2^62 - 2 on 64-bit, so the
  clamp never triggers there. On 32-bit it is 1,073,741,822 jiffies (12.4 days at HZ=1000) and the result
  fits in `unsigned long`.
* `secs_to_jiffies()` is `(unsigned long)((_secs) * HZ)` (`jiffies.h:540`): the multiplication happens in
  `unsigned int` for this parameter and would wrap. The report's reason for not using it is right.
* **Behaviour change, small and documented:** stock's `HZ * pgrant_timeout` wraps above 4,294,967 s
  (49.7 days). For example 4,294,968 s meant 0.7 s in stock; in v3 it means 49.7 days. This is a fix, and
  the commit message mentions it. A maintainer may want it as a separate patch.
* The purge test (`jiffies - last_used >= T`, `:187-188`) and the recorded expiry (`oldest + T`, `:458`) use
  the same helper, so the thread wakes exactly when the purge test becomes true.

### 4b. The long sleep (`:634-640`)

* **64-bit.** `schedule_timeout()` arms a timer for anything except `MAX_SCHEDULE_TIMEOUT`
  (`sleep_timeout.c:66-76`). The wheel forces very long timeouts to its capacity limit
  (`timer.c:571-572`). With HZ=1000 that is 12.04 to 12.23 days (15 days at HZ=100, 48 days at HZ=250).
  My model: `first timer fires after 1056964608 jiffies = 12.23 days; remaining timeout then
  4611686017370423294 jiffies`. The remaining time is not 0 and the condition is false, so
  `___wait_event()` sleeps again without returning. The thread's loop does not run.
  * Cost against v2: one timer enqueue and dequeue per idle sleep (stock pays that 10 times a second), and
    one wake-up per ring every 12 days.
  * No change in logic: `timeout == 0` (`:711`) cannot happen within 2^62 jiffies; freezing is the same.
  * The timer is not pinned, and the wheel does not move a timer between levels, so it fires once.
* **32-bit.** The wait ends after 2^30 jiffies (model: `wait ends at 1073741824 (< 2^31)`), goes to
  `purge_gnt_list`, and the purge refreshes `next_lru` whenever persistent grants are enabled. So `next_lru`
  is never more than 2^30 jiffies behind and `time_after_eq()` stays right. Without persistent grants
  `next_lru` is never used. The bug this fixes in v1/v2/v3-rc1 is real by source. **Model only; nothing ran
  on a 32-bit kernel**, as the report says. x86 Xen has no 32-bit backend kernels any more; this matters
  for arm32 only.
* Side remark for anyone who makes the 32-bit argument upstream: `buffer_squeeze_end` (`:629`, `:754`) has
  the same wrap problem on 32-bit, in stock too (after 24.8 idle days a long-past squeeze looks active).
  Pre-existing; in v3 it only makes such a ring fall back to the stock 100 ms polling.

## 5. `READ_ONCE(vbd->size)` (`:700`)

`vbd->size` is written by any ring thread of the disk in `xen_vbd_resize()` with `WRITE_ONCE` (`:550`) and
read by the other ring threads (`:700`) and by the size poll (`xenbus.c:539`). The one other write is in
`xen_vbd_create()` (`xenbus.c:604`), before the disk is put on the poll list (`:616`). The annotation is
right and complete. On x86-64 it changes nothing in the generated behaviour.

## 6. The separate patch: freezable wait for a halted ring

The change: `wait_event_interruptible(ring->shutdown_wq, kthread_should_stop())` becomes
`wait_event_freezable(ring->shutdown_wq, kthread_should_stop())` (`:738` on top of v3).

**Can freezing or thawing end the halt? No.**
* `wait_event_freezable()` is `___wait_event(..., TASK_INTERRUPTIBLE|TASK_FREEZABLE, ...)`
  (`wait.h:368-370`). It returns in two cases only: the condition is true, or a signal is pending. That is
  the same as the stock wait. Kernel threads ignore signals, and the freezer does not send them one
  (`freezer.c`: `fake_signal_wake_up()` is for user tasks only).
* Freeze: a thread sleeping in a `TASK_FREEZABLE` state is frozen where it sleeps
  (`__set_task_frozen()`); it does not run.
* Thaw: `__restore_freezer_state()` puts the saved sleeping state back and the thread is **not even woken**,
  unless a real wake-up arrived while it was frozen. A real wake-up only makes it re-check
  `kthread_should_stop()`.
* The only wake-up of `shutdown_wq` in the driver is in `xen_blkif_disconnect()`, after `kthread_stop()`
  (`xenbus.c:297-299`).

**Can a malicious frontend resume I/O through this? No.** The halt has never been a stored state: it is this
wait. If the wait ever returned early, the loop would call `do_block_io_op()` again and re-read the ring
index from the shared page, and a frontend that had repaired the index would get I/O again. The patch adds
no way for the wait to return early (previous paragraph), so the only way out is still a disconnect and
reconnect through xenstore, which starts a new thread, exactly as today. A frontend cannot trigger a
freeze of the backend domain in the first place.

**Other checks.**
* No lock is held at that point, so the "do not freeze with locks held" rule is kept
  (`WARN_ON_ONCE(debug_locks && p->lockdep_depth)` in `__set_task_frozen()` cannot fire).
* The late EOI of the event channel is still not sent while halted. Unchanged.
* `kthread_stop()` on a frozen thread waits until thaw. That is already true for every ring thread frozen
  in the main wait, in stock and v3. No new case.
* The size-poll kicks of v3 use `ring->wq`, not `shutdown_wq`; they do not touch the halted thread.
* Minimal: 2 lines. Builds on stock 6.18.64 with 0 warnings (their `v3-build-checkpatch.txt`).

**What is missing.**
* **The fix was never run.** Pre-fix failure: measured by me in round 2 (stock and v2, `rc=1` after 20 s).
  Post-fix pass: not measured. By the workspace rules this is a patch with a compile check, not a tested fix.
  One short run closes it: my round-2 step S2 (`verify-platform-fable-r2/orchestrate-r2.sh`: bogus ring
  index, then `pm_test=freezer`) with `platform/build/freezable-on-stock/xen-blkback.ko`. Expected: `rc=0`,
  the ring still halted after thaw (no response to a new request), reconnect works.
* The patch file is cut on top of v3 (`index 2554e05..de9e3f2`); on stock and mainline it applies with a
  142-line offset. For sending it should be regenerated on mainline, as an independent fix placed before
  the idle patch.
* The commit message says "suspend of the backend domain fails". What was measured is the freeze step of a
  suspend attempt (`pm_test=freezer`) in a qube. Real suspend, and dom0, were not tested.
  **No security impact demonstrated**; §1.9 says so. Nothing here meets the bar for contacting the Qubes
  security team.

## 7. RFC readiness

**blkback v3: ready for an RFC to xen-devel.** All six small fixes from my round-2 §6 are in (the resize
item was optional and is described in the commit message instead). I found no defect in the delta.

Before sending:
1. A `Signed-off-by` from the human submitter. The `Co-authored-by: sisyphus-dev-ai` trailer is a lab rule;
   the kernel does not accept it as is (checkpatch warns). The submitter should check the current
   `Documentation/process/coding-assistants.rst` in mainline for how to credit tool help.
2. In the cover letter, state the testing as it is: one lab run of v3 with a qube as backend and a normal
   Linux frontend; hostile-frontend, resize, memory-pressure and freezer tests ran on v2 only; no dom0, no
   real suspend, 2 rings, x86-64 only; arm64 and 32-bit by reasoning and models only.
3. Wording corrections (not code): 100 against 101 jiffies (§3a); "plus timer rounding" and the single-batch
   scope of the "96 ms" figure (§3b).

Optional, a maintainer may ask for them:
* Split into a series: publish-after-init, the timeout helper (a behaviour fix), then the idle sleep.
* Read `pgrant_timeout` once per use (§2).
* `smp_store_mb()` on the thread side.

**Shipping to users: still no.** The conditions in §1.8 of the report are complete and none is met. Item 10
there (repeat the round-2 tests on v3) matters most now: v3 rewrote the kick, the purge gate and the idle
sleep, and only one benign run covers them.

**Freezer patch: hold until the test in §6 has run**, then send it on its own.

## 8. Corrections for `notes/platform.md`

1. Changelog item 3 and §1.4 item 5, "the purge runs at most once per 100 ms, as before": add that stock's
   minimum is 101 jiffies and v3's is 100.
2. §1.4 model table and "no later than stock": add that a later batch can be unmapped up to about 107 ms
   after its expiry when the first batch's unmap work is still pending (timer rounding of the plain 100 ms
   sleep), against 103 ms for an idle stock ring.
3. §1.9: the patch is cut on top of v3; regenerate it on mainline before sending. State the expected result
   of the missing test.
4. Everything else in the round-3 changelog, §1.4 and §1.6-§1.9 that I checked is accurate, including the
   litmus quote, the x86/arm64 statement, the 12-day timer, the "model only" and "not run" labels, and the
   statement that the hostile-frontend runs are evidence for v2 only.

## 9. Clean-up and limits

* No lab access, no qubes created, nothing installed.
* Files I created: `verify-platform-fable-r3/` on the AWS host (about 300 KB: nine kernel source files, three
  scripts, three outputs) and this note. Local scratch in `/tmp/opencode/fable-r3-platform/` (my own
  directory, a few KB) was removed file by file.
* Limits: source and models only. The models are mine and simple; they are not `herd7` and not a kernel.
  HZ=1000 only in the sleep model.
