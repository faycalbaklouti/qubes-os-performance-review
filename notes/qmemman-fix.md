# qmemman: stop moving memory back and forth on every meminfo update — fix, tests, replays, live lab

Area `qmemman-fix`, 2026-12-08, subagent on `anthropic/claude-opus-5-5`. Builds on
`notes/dom0-mgmt.md` (findings 1 and 2) and its two verifier reports; round 2 folds in the adversarial
reviews of round 1: `notes/verify-qmemman-fix-gemini.md` (Gemini) and `notes/verify-qmemman-fix-fable.md`
(Fable); round 3 folds in the reviews of round 2: `notes/verify-qmemman-fix-gemini-r2.md` (Gemini: ship)
and `notes/verify-qmemman-fix-fable-r2.md` (Fable: not final yet); round 4 applies the wording corrections
of the round-3 reviews, which both say "ship as a draft PR": `notes/verify-qmemman-fix-gemini-r3.md` and
`notes/verify-qmemman-fix-fable-r3.md`. Everything is under
`aws:/srv/qubes-lab/runs/perf-broad-20261208/qmemman-fix/`.

## Changelog

| round | commit (main / release4.3) | what changed |
|---|---|---|
| 1 | `be9ed466` / `fd25de8a` (tags `qmemman-fix-v1`, `qmemman-fix-v1-r4.3`; patch kept in `qmemman-fix/v1/`) | significance test without the rounding residual; 5 s leading-edge rate limit for surplus-only balances with a qmemmand timer; avail file written on skipped/postponed balances; follow-up after an aborted balance |
| 2 | **`485de597` / `a80f6abb`** (single commit, autosquashed from 5 fixups on `perf/qmemman-churn-dev`, each fixup in `qmemman-fix/round2-fixups/`) | (1) stale `force_refresh_domain_list` no longer blocks the deferred balance or makes the timer re-arm forever (Gemini bug A, Fable 4b); (2) timer global assigned only after a successful `start()` (Gemini bug B, Fable 4a); (3) no postponing after a qube's used memory grew > 300 MiB since the last balance (Fable claim 3, starvation regression); (4) no postponing at a qube's first meminfo report (Gemini 3, boot expansion delay); (5) avail file computed from refreshed `mem_actual` after a balance, written on the abort path, not rewritten when unchanged, write errors logged (Fable claim 5, Gemini 5) |
| 2 | series `perf/qmemman-series` (main) / `perf/qmemman-series-r4.3` | the fix + dom0-mgmt 0001 (skip unchanged targets, rebased), 0002 (static-max read), 0003 reworked to a `handle_request()` loop; each commit with its own test |
| 3 | **`755bee58` / `1b1112e9`** (tags `qmemman-fix-r3`, `qmemman-fix-r3-r4.3`; 2 more fixups on `perf/qmemman-churn-dev`, in `qmemman-fix/round3-fixups/0001-0002`) | (1) the growth bypass counts a qube's growth only up to its maxmem and ignores a qube whose target already is its maxmem, so a qube writing ever larger numbers no longer switches the rate limit off for everybody (Fable correction 1, Gemini 3); (2) `has_unknown_domains()` runs inside the timer's `try`; a failure is logged and retried after the interval (Fable 4) |
| 3 | series (tags `qmemman-series-r3`, `qmemman-series-r3-r4.3`): main `755bee58 45e2f0df 6600ee81 b96b1a37 94b40402`, release4.3 `1b1112e9 ac2232f2 88dcc04c a1a60ca4 5a7098bc` | commit 2 never skips a domain's **first** `mem_set()` (Fable 5; `amend!` commits `round3-fixups/0003-0004`, message now quotes the replay's 55 skipped writes); **new commit 5**, a robustness fix of existing upstream code, not part of the performance change: meminfo values above 2^40 KiB are rejected like other invalid input (Fable side observation 6) |
| 3 | report | §6 "capped qube" sentence corrected, and the commit message now says what the bypass counts; Fable's 10-scenario real-hardware A/B plan added as the required next step (§10); GPG note for the submitter (§2, §10) |
| 4 | **`9d4b0bee` / `e81ca7e3`** (tags `qmemman-fix-r4`, `qmemman-fix-r4-r4.3`; on `perf/qmemman-churn-dev` one test-only fixup and one `amend!` commit, in `qmemman-fix/round4-fixups/0001-0002`) | **no behaviour change.** Message: one qube cannot switch the rate limit off, two qubes taking turns can, and the rate limit is not a defence (Fable r3 correction 1). Test: `TC_40 run_timers()` fails after 100 timer runs in one call, so the mutant that caused the 05:15 UTC host OOM now fails in seconds (§3) |
| 4 | series (tags `qmemman-series-r4`, `qmemman-series-r4-r4.3`): main `9d4b0bee 102f8f33 d34c28f0 db99de02 0909d464`, release4.3 `e81ca7e3 940e2583 daa6d551 a228487b e82e6399` | commit 5 message: "a few hundred digits (about 306)" instead of "a few thousand", still "not demonstrated on a live system" (`amend!` commit `round4-fixups/0003`); commits 2–4 changed only in their parent |
| 4 | report | §4.5, §6 and the summary give the bound for **one** qube and add Fable's two-qube result; the claim "balance count at or below today's in every hostile run" is removed; §4.3, §6 and §7 name a second exception to "never shorter of memory than today"; §8 has the corrected digit count; §3 records the 05:15 UTC OOM and the test guard |

Round-2 wording corrections from the reviews are applied below: #11121 is an **open-loop replay** of an
issue upstream still marks "needs diagnosis" (the patch limits the rate of the oscillation, it does not
remove its cause); the "never shorter of memory than today" claim is restated with its one exception;
lock-wait maximum is reported; both security nuances are added. Round 3 corrects one security sentence
(§6): the rate limit is a performance measure; round 2 could be switched off by one qube, round 3 cannot be
switched off that way, but the patch is not presented as reducing what a hostile qube can signal. Round 4
(Fable r3): that holds for one qube only; two cooperating qubes still switch it off (§4.5, §6).

## Summary

**What breaks today, in one sentence:** every time any qube's memory use changes by 30 MB, qmemman
recomputes the memory target of *every* qube, so memory is pushed back and forth between qubes several
times per second, the qubes' balloon drivers burn CPU following it, and qmemmand spends most of its time
sleeping in its balance loop while it holds the lock that VM starts need.

**The fix (one commit, 3 files, +982/−21 of which 787 lines are tests):**
1. The significance test no longer counts the 0.1 % of memory that `balance()` deliberately leaves free
   (nor memory no qube can take because all are at maxmem) as an imbalance.
2. Balances that only redistribute *surplus* memory run at most once every 5 s: the first after a quiet
   period at once (leading edge), later ones recomputed at the end of the window by a timer that new
   updates cannot push back. Applied at once, as today: a qube below its preferred memory, low Xen free
   memory, not enough memory for every qube's preferred memory, a qube whose used memory grew by more
   than 300 MiB since the last balance (counted only up to its maxmem, and only while its target is
   below its maxmem), and a qube's first meminfo report. VM start (`do_balloon`) unchanged.
3. The timer waits only while Xen runs a domain qmemman does not know yet (#1389); `qmemman-avail-mem`
   is current after every decision (incl. right after a balance) and not rewritten when unchanged.

**Numbers (tier in brackets; round-3 code, unchanged in round 4; simulator drives the real qmemmand glue):**

| what | before → after | tier |
|---|---|---|
| #11121 debug log, open-loop replay (82 s): rebalances / target writes / gross target movement | 337 → 17 (−95 %) / 2696 → 135 (−95 %; 80 with series commit 2) / 179 → 29 GiB (−84 %) | MODEL (real code, recorded input) |
| same: time `GLOBAL_LOCK` is held / wait of a VM-start request for it: mean, max | 82 % → 13 % / 112 → 36 ms, **602 → 799 ms** | MODEL |
| user's machine (real own-meminfo traces + matched model): busy qube's target writes / its gross movement | −80…−86 % / −57…−58 % | MODEL on REAL-HW input |
| Fable's growth cases, 10 machines × 6–8 seeds: time some qube has less memory than it uses | today 0 in 5 cases → v1 2.4–6.9 qube-s in 2 of them → **final 0**; final ≤ today in 9 of these 10 cases. Known exceptions: overcommitted 8 GiB/5 qubes 1.1 → 1.7 qube-s (worst shortfall 39 → 15 MiB); and (Fable r3) maxmem raised 1500 → 8000 MiB exactly when a 1 GiB/s growth starts: 0 → 2.5 s short by up to 240 MiB (the realistic variant equals today) | MODEL |
| quiet desktop, `set_mem` + shutdown inside a window (Gemini bug A) | v1: 3014 MiB stranded, a timer thread every 5 s → final: handed out after 5.1 s, 1 timer | MODEL (real glue) |
| **one** hostile qube writing ever larger meminfo numbers (Fable's counter, 60 s, 6 seeds): applied balances per minute | today 131 → round 2 123 → **round 3 12.7** (= 12.7 with no attacker) | MODEL (real code, Fable's harness) |
| **two** cooperating hostile qubes taking turns rising by 301 MiB (Fable r3, 6 seeds): applied balances per minute | 10 reports/s: today 201.8 → rounds 2 and 3 170.7 (12.7 with no attacker); 50 reports/s: today 228–233 → round 3 387–397, **more than today**, while the honest qubes' targets move 9–11 GiB against 124–128 GiB today | MODEL (Fable's harness) |
| qube whose target already is its maxmem steps its usage +305 MiB nine times in 0.9 s (Gemini's case, rebuilt) | immediate balances today 9 → round 2 9 → **round 3 1** (+1 by the timer), same final targets | MODEL |
| a qube writes a 400-digit meminfo value (existing upstream bug, series commit 5) | `balance()` and `balloon()` raise `OverflowError` on upstream → value rejected as invalid | UNIT (not tested live) |
| nested lab, 305 s windows, stock → patched (v1) → stock: `memory/target` / `static-max` writes | 1667 / 1390 → **0 / 0** → 1562 / 1269 | LAB-LIVE (counts only, round-1 code) |
| unit tests of the fix (30 new): upstream / v1 / round-2 code / final, main and release4.3 | 25 fail / 13 fail / 4 fail / **37 pass** (42 with the 5-commit series) | UNIT |

The patch was never run on real hardware. Round 3 was reviewed by Gemini and Fable: both say "ship as a
draft PR", with wording corrections only, which round 4 applies (plus one test guard, no behaviour
change); round 4 itself has not been reviewed. The real-hardware A/B plan in §10 is the required next
step before any performance claim.

## Evidence tiers (kept apart)
- **UNIT** — pytest on the real source (`qubes/tests/qmemman.py`), each new test failing before and
  passing after its change.
- **MODEL** — `sim/sim.py`: discrete-time simulation running the **real** `SystemState` and, since
  round 2, the **real** `XSWatcher.meminfo_changed()` / `domain_list_changed()`,
  `QMemmanReqHandler.handle()` (VM start, `set_mem`, failed start) and timer functions of each variant,
  against a fake Xen / xenstore and a simulated clock; watch events FIFO (round 1 put `@introduceDomain`
  first and emulated the glue, which hid Gemini's bug A). Modelled: balloon speed (1 GiB/s or instant),
  Linux balloon retry backoff, meminfo-writer (100 ms poll, 30/15 MB rules), guest demand, 2 ms per
  event. Validation for the unmodified code: the #11121 replay gives 356 balances / 2848 mem-sets /
  182.8 GiB (instant balloons) vs 354–369 / ~2832 / ~182 GiB in the log, and 66.6 s of lock-held
  wait-loop sleeps at 1 GiB/s vs 64.1 s in the log. Nothing validates it for the patched daemon (Fable).
- **THREAD** — real `threading.Timer` and `GLOBAL_LOCK`, real clock, fake state (`sim/timer_realthread.py`).
- **LAB-LIVE** — nested lab (Qubes 4.3.2, qubes-core-dom0 4.3.53, Xen 4.19.6-6), counts only.
- **REAL-HW** — inputs only: traces from `disp4869` on the user's machine and the #11121 debug log.

## 1. What is wrong (recap, only what the design depends on)

`qmemmand` runs `do_balance()` for every `memory/meminfo` update of any qube
(`qubes/tools/qmemmand.py:146-169`). `balance_when_enough_mem()` (`algo.py:109-174`) gives every qube
`0.999 × pref × T/P`, so a change in one qube's `pref` moves every qube; the movement is amplified by
`T/P` (memory being balanced / sum of prefs). `is_balance_req_significant()` (`systemstate.py:401-435`)
accepts the request if the moved memory plus `abs(xenfree − 50 MiB)` exceeds 150 MiB.

- **(a) Threshold erosion**: after a balance `xenfree − 50 MiB` settles at `0.001 × T` (the `0.999`
  rounding guard), so the fixed 150 MiB threshold shrinks with RAM (by ~65 MiB on 64 GiB, gone at
  ~150 GiB); when all qubes are at maxmem the unassignable free memory makes **every** update significant
  (dom0-mgmt finding 2). Both the `0.999` factor and the `abs(xenfree − XEN_FREE_MEM_LEFT)` term date from
  2010-09-16 (`c4115192`, `eea01fba`), when 0.1 % of RAM was ~4 MiB.
- **(b) Coupling + amplification**: on the #11121 machine (T/P ≈ 3.2) a median 36 MiB meminfo change moved
  a median 495 MiB of targets; four qubes described as idle kept qmemman at 4.3 balances/s;
  `sim/loganalysis.py`: 641 wait-loop sleeps = 64.1 s of the 82.3 s window (78 %) with `GLOBAL_LOCK` held,
  and 255 of 661 meminfo events were processed after their value had already been overwritten.
- **(c) Transient low xenfree**: 0 such decisions in the log and 0 in the simulator for the unmodified
  code (#11121 replay, low-memory stress case, user's-machine model; `results/low-xenfree-path.txt`).
  Left alone; that fast path still bypasses the rate limit.

**What #11121 is and is not (Fable):** QubesOS/qubes-issues#11121 ("qmemman constantly tries to give
memory to preloaded disposables") is open and labelled *needs diagnosis*; the maintainers could not
reproduce it. Its log contains three paused preloaded disposables. The replay used here is **open-loop**:
it feeds the recorded meminfo values back at the recorded (dequeue) times whatever the patched daemon
does. Both reviewers found hints of a feedback loop between target changes and reported usage on that
machine (Fable: r = +0.33…+0.35 in three qubes; Gemini: memory-hotplug section onlining), unproven. If it
is feedback, the real effect can be larger or smaller than the replay. The patch turns 4.3 small
rebalances per second into one larger one every 5 s (16 of 17 are timer runs); it limits the rate of
the oscillation, it does not remove its cause. The commit says "Related to", not "Fixes".

## 2. The change

Branch `perf/qmemman-churn` → **`9d4b0bee`** (main 73933dd, current upstream tip, unchanged in fresh
GitHub clones today); `perf/qmemman-churn-r4.3` → **`e81ca7e3`** (release4.3 16d5a73 = 4.3.53, clean
cherry-pick). Patch: `qmemman-fix/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch`
(== `git format-patch` of `9d4b0bee`; also in `patches/qubes-core-admin/qmemman-churn/`; `git am` applies it
alone to fresh GitHub clones of main and release4.3). Round 4 changed only the commit message and one test
helper; the code is that of round 3. Author/committer
`faycalbaklouti <133955468+faycalbaklouti@users.noreply.github.com>` (git config of this environment),
trailer `Co-authored-by: sisyphus-dev-ai <…>`. **Not GPG-signed:** the signing key is not on the AWS host,
so the submitter has to sign every commit with their own key before opening a PR (for example
`git rebase --exec 'git commit --amend --no-edit -S' origin/main` on the series branch; this changes the
hashes quoted here). The development history with one fixup per review point is kept on
`perf/qmemman-churn-dev` (`be9ed466` + 5 round-2 + 2 round-3 fixups + the round-4 test fixup and an
`amend!` commit carrying the message; `git rebase -i --autosquash origin/main` gives exactly `9d4b0bee`,
tree and message); later corrections can be added the same way.

### 2.1 Design decisions

1. **Fix (a) directly, `algo.py` untouched**: `is_balance_req_significant()` replaces
   `abs(xenfree − XEN_FREE_MEM_LEFT)` by `abs(Σ (memset − last_target))`, the net memory the request takes
   from or gives back to Xen. In steady state that is 0; when memory appears in Xen (VM shut down) it is the
   amount handed out (Gemini proved any assignable surplus > 75 MiB stays significant; Fable's 150 000
   random states: every balance the patch skips but today's code runs hands out < 75 MiB, or memory nobody
   can take).
2. **Rate-limit only surplus redistribution, conserving, leading edge** (`postpone_balance()`): a
   significant, non-urgent request is postponed only if the last applied balance was < 5 s ago **and**
   none of these holds: `total_available_mem ≤ 0`; some qube's used memory grew by more than
   `MAX_GROWTH_WITHOUT_BALANCE` = 300 MiB since the last applied balance; some qube reported its used
   memory for the first time since then. Urgent requests (`is_balance_req_urgent()`, the old fast paths
   moved unchanged: qube below pref gaining > 15 MiB, Xen free > 15 MiB under the reserve) are never
   postponed. The due time `last_balance_time + 5 s` is set once; the timer recomputes the whole balance
   from the then current state, so nothing is "held" and memory is conserved.
3. **Growth bypass (round 2, Fable's model fix)**: without it a growing qube's target stays fixed until its
   use reaches target/1.3; the urgent balance then needs ~0.6 s (donors release first) and a qube growing
   ~1 GiB/s ran 70–94 MiB short for 0.5–1.8 s in 4–5 of 6 seeds. The baseline (`last_balance_used`) is
   reset at every applied balance; a decrease does not count. 300 MiB keeps the #11121 result unchanged
   (17 rebalances, 29.0 GiB; 200–300 MiB identical, 150 MiB halves the gain: 38 / 64.3 GiB,
   `results/round2/growth-threshold-sweep.txt`). **Round 3 limits (Fable correction 1, Gemini 3):** the
   reported value is qube-controlled and unbounded, so round 2 let one qube that writes ever larger numbers
   keep "some qube grew > 300 MiB" true and switch the limit off for every qube. Now the growth is counted
   as `min(used, maxmem) − min(baseline, maxmem)` (more than maxmem cannot be given anyway), and a qube
   whose target already equals its maxmem does not trigger the bypass at all (it cannot get more; Gemini
   showed that its rising `pref` could otherwise still shift memory between two other qubes through the
   equal split of the remainder in `balance_when_enough_mem()` until `pref` reaches maxmem). The shortage
   figures of all 10 growth cases and the #11121 replay of the fix are unchanged by this; three growth
   cases need 7–19 fewer rebalances (§4.3, §4.1). Tests `TC_20 test_007-009`. **This stops one qube, not
   two** (Fable r3): the baseline is renewed at every applied balance, so two qubes that take turns (A
   rises, A drops, B rises, …) get every rise applied at once (§4.5). A later refinement Fable suggests,
   not done here: fire the bypass only when the growing qube's headroom (`last_target` minus its new
   `pref`) is actually small; it would need the starvation cases re-run.
4. **First-report bypass (round 2, Gemini 3)**: a new qube (memory 400, maxmem 4000) whose first report
   (≈ 240 MiB used, pref 312 < 384 MiB) is not urgent waited up to 5 s for its share. It reuses the growth
   baseline: a domain without a baseline is new. A qube alternating invalid and valid meminfo therefore
   gets at most one such balance per applied balance.
5. **Timer** (`qmemmand.py`): `schedule_deferred_balance()` (called with `GLOBAL_LOCK` held after every
   watcher balance) starts at most one pending `threading.Timer`, assigning the global only after
   `start()` succeeded (round 2); `deferred_balance()` takes the lock, balances, re-arms if needed, and
   logs failures. **`force_refresh_domain_list` (round 2)**: set only after `do_balloon()` freed memory
   for a new domain (not after `set_mem()` for preloaded disposables or failed requests), cleared by every
   `domain_list_changed()`; the timer waits (retry after 5 s) only while Xen runs a non-dying domain that
   is not in `dom_dict` (`has_unknown_domains()`), otherwise it clears a stale flag and balances. Round 3:
   that hypercall runs inside the timer's `try`, and the due time is moved on before it, so a failure is
   logged and retried after 5 s instead of leaving the timer thread with an exception (`TC_30 test_005`,
   real-thread case 5). A failure inside `do_balance()` itself is logged and **not** retried (the due time
   is cleared before the call); that balance then waits for the next event, as in round 2 (Fable r3). The
   timer never touches the watcher's xenstore handle.
6. **`qmemman-avail-mem`**: written by `update_avail_mem_file()` on every `do_balance()` exit including
   the abort path, after a balance from refreshed `mem_actual` (round 2: it was too low by the memory just
   handed out — 1082 MiB in Fable's test, 1.55 GiB in mine; an existing upstream bug made larger by
   coalescing), skipped when the value is unchanged (round 2), write errors logged instead of aborting the
   decision (round 2).
7. **Interval 5 s** (unchanged): #11121 3/5/10 s → −92/−95/−97 % rebalances, −86/−84/−96 % movement,
   lock-wait max 597/799/494 ms; user's-machine model −78/−86/−92 % busy-qube writes.

**Why both the significance fix and the rate limit (unchanged argument, round-2 numbers):** fix (a) alone
does nothing on #11121 (−0 %) but removes 36–37 % of the busy qube's target writes on the user's
tighter machine and all 775 no-op balances when everything is at maxmem; the rate limit alone leaves 24
no-op balances there (`results/rl-all-at-maxmem.txt`, round 1) and is what fixes high-T/P machines.

**Rejected:** scaled threshold (−17 % movement on #11121, stale avail file); "hold before shrinking"
(non-conserving: starves growers, 500 ms lock stalls, false `no_progress`); changing the `0.999` factor
(changes every target); trailing-edge debounce (a meminfo flood would postpone everyone); select() on the
xenstore fd (depends on libxenstore internals); urgency at `target < 1.15 × pref` instead of the growth
bypass (on the user's machine, T/P 1.015–1.05, every qube would always be "urgent").

### 2.2 Diff (code; the 787 test lines are in the patch file)

```diff
diff --git a/qubes/qmemman/systemstate.py b/qubes/qmemman/systemstate.py
index 8aa3f0cf..5c799262 100644
--- a/qubes/qmemman/systemstate.py
+++ b/qubes/qmemman/systemstate.py
@@ -41,6 +41,12 @@ CHECK_PERIOD_S = 3
 CHECK_MB_S = 100
 MIN_TOTAL_MEMORY_TRANSFER = 150 * 1024 * 1024
 MIN_MEM_CHANGE_WHEN_UNDER_PREF = 15 * 1024 * 1024
+#: minimum time between two balances that only redistribute surplus memory,
+#: see :py:meth:`SystemState.postpone_balance`
+MIN_SURPLUS_BALANCE_INTERVAL_S = 5
+#: do not postpone a balance when the used memory of some domain grew by more
+#: than this since the last balance
+MAX_GROWTH_WITHOUT_BALANCE = 300 * 1024 * 1024
 #: number of loop iterations for CHECK_PERIOD_S seconds
 CHECK_PERIOD = max(1, int((CHECK_PERIOD_S + 0.0) / BALLOON_DELAY))
 #: number of free memory bytes expected to get during CHECK_PERIOD_S
@@ -58,6 +64,14 @@ class SystemState:
         self.xc: xen.lowlevel.xc.xc = None
         self.xs: xen.lowlevel.xs.xs = None
         self.all_phys_mem: int = 0
+        #: time.monotonic() of the last balance that set memory targets
+        self.last_balance_time: Optional[float] = None
+        #: time.monotonic() when a postponed balance is due, or None
+        self.deferred_balance_time: Optional[float] = None
+        #: used memory of each domain at the last balance
+        self.last_balance_used: dict[str, int] = {}
+        #: last value written to qubes.config.qmemman_avail_mem_file
+        self.last_avail_mem: Optional[int] = None
 
     def init(self) -> None:
         self.xc = xen.lowlevel.xc.xc()
@@ -85,6 +99,15 @@ class SystemState:
     def del_domain(self, domid) -> None:
         self.log.debug("del_domain(domid={!r})".format(domid))
         self.dom_dict.pop(domid)
+        self.last_balance_used.pop(domid, None)
+
+    def has_unknown_domains(self) -> bool:
+        """Does Xen run a domain that was not added with add_domain()?"""
+        return any(
+            str(domain["domid"]) not in self.dom_dict
+            for domain in self.xc.domain_getinfo()
+            if not domain["dying"]
+        )
 
     def get_free_xen_mem(self) -> int:
         xen_free = int(
@@ -396,17 +419,9 @@ class SystemState:
         )
         self.do_balance()
 
-    # Is the computed balance request big enough so that we do not trash with
-    # small adjustments.
-    def is_balance_req_significant(self, memset_reqs, xenfree) -> bool:
-        self.log.debug(
-            "is_balance_req_significant(memset_reqs={}, xenfree={})".format(
-                memset_reqs, xenfree
-            )
-        )
-
-        total_mem_transfer = 0
-
+    # Does the computed balance request give memory to a domain below its
+    # preferred memory, or is Xen free memory too low?
+    def is_balance_req_urgent(self, memset_reqs, xenfree) -> bool:
         # If xenfree to low, return immediately.
         if XEN_FREE_MEM_LEFT - xenfree > MIN_MEM_CHANGE_WHEN_UNDER_PREF:
             self.log.debug("xenfree is too low, returning")
@@ -415,7 +430,6 @@ class SystemState:
         for domid, memset in memset_reqs:
             last_target = self.dom_dict[domid].last_target
             mem_change = memset - last_target
-            total_mem_transfer += abs(mem_change)
             pref = qubes.qmemman.algo.pref_mem(self.dom_dict[domid])
 
             if (
@@ -426,14 +440,87 @@ class SystemState:
                     "dom {} is below pref, allowing balance".format(domid)
                 )
                 return True
+        return False
+
+    # Is the computed balance request big enough so that we do not trash with
+    # small adjustments.
+    def is_balance_req_significant(self, memset_reqs, xenfree) -> bool:
+        self.log.debug(
+            "is_balance_req_significant(memset_reqs={}, xenfree={})".format(
+                memset_reqs, xenfree
+            )
+        )
+
+        if self.is_balance_req_urgent(memset_reqs, xenfree):
+            return True
+
+        total_mem_transfer = 0
+        # Memory that the request takes from (or gives back to) Xen free
+        # memory. Do not use the distance of xenfree from XEN_FREE_MEM_LEFT:
+        # balance() leaves 0.1% of the balanced memory (and any memory above
+        # all domains' maxmem) free on purpose, so that distance never goes
+        # to zero and would make every small request significant.
+        total_mem_change = 0
+        for domid, memset in memset_reqs:
+            mem_change = memset - self.dom_dict[domid].last_target
+            total_mem_transfer += abs(mem_change)
+            total_mem_change += mem_change
 
         ret = (
-            total_mem_transfer + abs(xenfree - XEN_FREE_MEM_LEFT)
+            total_mem_transfer + abs(total_mem_change)
             > MIN_TOTAL_MEMORY_TRANSFER
         )
         self.log.debug("is_balance_req_significant return {}".format(ret))
         return ret
 
+    def postpone_balance(self, xenfree) -> bool:
+        """Rate limit balances that only redistribute surplus memory.
+
+        Every meminfo update changes the proportional share of every domain,
+        so without a limit memory is moved back and forth between all domains
+        several times per second. Such a balance is postponed until
+        :py:data:`MIN_SURPLUS_BALANCE_INTERVAL_S` after the previous balance
+        (later updates do not move that time) and recomputed then from the
+        current state, see :py:attr:`deferred_balance_time`. The caller must
+        not postpone requests that give memory to a domain below its preferred
+        memory or that are needed because Xen free memory is too low; requests
+        made when there is not enough memory for every domain's preferred
+        memory, after a domain's used memory grew by more than
+        :py:data:`MAX_GROWTH_WITHOUT_BALANCE`, or after a domain reported its
+        used memory for the first time, are not postponed either.
+        """
+        if self.last_balance_time is None:
+            return False
+        now = time.monotonic()
+        due = self.last_balance_time + MIN_SURPLUS_BALANCE_INTERVAL_S
+        if now >= due:
+            return False
+        for domid, dom in self.dom_dict.items():
+            if dom.mem_used is None or dom.mem_max is None:
+                continue
+            used = self.last_balance_used.get(domid)
+            # A new domain should get its share at once.
+            if used is None:
+                return False
+            # A growing domain's target is not raised until it is below its
+            # preferred memory, by then a fast growing domain could run out
+            # of it. Count the growth only up to maxmem (the reported value
+            # is not trusted) and only while the domain can get more memory.
+            if dom.last_target < dom.mem_max and (
+                min(dom.mem_used, dom.mem_max) - min(used, dom.mem_max)
+                > MAX_GROWTH_WITHOUT_BALANCE
+            ):
+                return False
+        mem_dict = qubes.qmemman.algo.mem_info(
+            xenfree - XEN_FREE_MEM_LEFT, self.dom_dict
+        )
+        if mem_dict["total_available_mem"] <= 0:
+            return False
+        if self.deferred_balance_time is None:
+            self.deferred_balance_time = due
+        self.log.debug("balance postponed by {:.1f}s".format(due - now))
+        return True
+
     def print_stats(self, xenfree, memset_reqs) -> None:
         for domid, dom in self.dom_dict.items():
             if dom.mem_used is not None:
@@ -500,8 +587,19 @@ class SystemState:
         memset_reqs = qubes.qmemman.algo.balance(
             xenfree - XEN_FREE_MEM_LEFT, self.dom_dict
         )
-        if not self.is_balance_req_significant(memset_reqs, xenfree):
+        if not self.is_balance_req_urgent(memset_reqs, xenfree) and (
+            not self.is_balance_req_significant(memset_reqs, xenfree)
+            or self.postpone_balance(xenfree)
+        ):
+            self.update_avail_mem_file(xenfree)
             return
+        self.last_balance_time = time.monotonic()
+        self.deferred_balance_time = None
+        self.last_balance_used = {
+            domid: dom.mem_used
+            for domid, dom in self.dom_dict.items()
+            if dom.mem_used is not None
+        }
 
         self.print_stats(xenfree, memset_reqs)
 
@@ -542,19 +640,37 @@ class SystemState:
                         + dom.mem_actual
                         - XEN_FREE_MEM_LEFT,
                     )
+                    # distribute the rest later, even without meminfo updates
+                    self.deferred_balance_time = (
+                        time.monotonic() + MIN_SURPLUS_BALANCE_INTERVAL_S
+                    )
+                    self.refresh_mem_actual()
+                    self.update_avail_mem_file(self.get_free_xen_mem())
                     return
 
             if dom.paused:
                 continue
             self.mem_set(domid, mem)
 
-        xenfree = self.get_free_xen_mem()
+        # mem_actual must include the targets just set
+        self.refresh_mem_actual()
+        self.update_avail_mem_file(self.get_free_xen_mem())
+
+    def update_avail_mem_file(self, xenfree) -> None:
         mem_dict = qubes.qmemman.algo.mem_info(
             xenfree - XEN_FREE_MEM_LEFT, self.dom_dict
         )
+        avail_mem = mem_dict["total_available_mem"]
+        if avail_mem == self.last_avail_mem:
+            return
         avail_mem_file = qubes.config.qmemman_avail_mem_file
         avail_mem_file_tmp = Path(avail_mem_file).with_suffix(".tmp")
-        with open(avail_mem_file_tmp, "w", encoding="ascii") as file:
-            file.write(str(mem_dict["total_available_mem"]))
-        os.chmod(avail_mem_file_tmp, 0o644)
-        os.replace(avail_mem_file_tmp, avail_mem_file)
+        try:
+            with open(avail_mem_file_tmp, "w", encoding="ascii") as file:
+                file.write(str(avail_mem))
+            os.chmod(avail_mem_file_tmp, 0o644)
+            os.replace(avail_mem_file_tmp, avail_mem_file)
+        except OSError:
+            self.log.exception("Failed to write {}".format(avail_mem_file))
+            return
+        self.last_avail_mem = avail_mem
diff --git a/qubes/tools/qmemmand.py b/qubes/tools/qmemmand.py
index bdb8a80f..dca5f248 100644
--- a/qubes/tools/qmemmand.py
+++ b/qubes/tools/qmemmand.py
@@ -27,8 +27,9 @@ import os
 import socket
 import sys
 import threading
+import time
 from dataclasses import dataclass
-from typing import Callable, Any
+from typing import Callable, Any, Optional
 
 import xen.lowlevel.xs  # pylint: disable=import-error
 
@@ -49,6 +50,55 @@ system_state = qubes.qmemman.systemstate.SystemState()
 # process requested memory for a new VM, before releasing the lock. Then
 # XS_Watcher will check this flag before processing other event.
 force_refresh_domain_list = False
+#: timer running a balance postponed by system_state.do_balance()
+deferred_balance_timer: Optional[threading.Timer] = None
+
+
+def schedule_deferred_balance():
+    """Start a timer for the balance postponed by do_balance(), if any.
+
+    Must be called with GLOBAL_LOCK held.
+    """
+    global deferred_balance_timer
+    due = system_state.deferred_balance_time
+    if due is None or deferred_balance_timer is not None:
+        return
+    timer = threading.Timer(max(0.0, due - time.monotonic()), deferred_balance)
+    timer.daemon = True
+    timer.start()
+    deferred_balance_timer = timer
+
+
+def deferred_balance():
+    global deferred_balance_timer, force_refresh_domain_list
+    with GLOBAL_LOCK:
+        deferred_balance_timer = None
+        due = system_state.deferred_balance_time
+        if due is not None and due <= time.monotonic():
+            # try later, unless the balance below runs
+            system_state.deferred_balance_time = (
+                time.monotonic()
+                + qubes.qmemman.systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
+            )
+            try:
+                # XSWatcher must add a new domain first
+                if not (
+                    force_refresh_domain_list
+                    and system_state.has_unknown_domains()
+                ):
+                    force_refresh_domain_list = False
+                    system_state.deferred_balance_time = None
+                    system_state.do_balance()
+            except:  # pylint: disable=bare-except
+                logging.getLogger("qmemman.daemon").exception(
+                    "Deferred balance failed"
+                )
+        try:
+            schedule_deferred_balance()
+        except:  # pylint: disable=bare-except
+            logging.getLogger("qmemman.daemon").exception(
+                "Scheduling a deferred balance failed"
+            )
 
 
 def unique_per_list(list1, list2):
@@ -130,12 +180,15 @@ class XSWatcher:
                 )
                 self.watch_token_dict.pop(domid)
                 system_state.del_domain(domid)
+            global force_refresh_domain_list
+            force_refresh_domain_list = False
 
             if not refresh_only:
                 try:
                     system_state.do_balance()
                 except:  # pylint: disable=bare-except
                     self.log.exception("do_balance() failed")
+                schedule_deferred_balance()
         except:  # pylint: disable=bare-except
             self.log.exception("Updating domain list failed")
         finally:
@@ -164,6 +217,7 @@ class XSWatcher:
                     return
 
                 system_state.refresh_meminfo(domid, untrusted_meminfo_key)
+                schedule_deferred_balance()
             except:  # pylint: disable=bare-except
                 self.log.exception("Updating meminfo for %s failed", domid)
         self.log.debug("GLOBAL_LOCK released")
@@ -189,6 +243,9 @@ class QMemmanReqHandler(socketserver.BaseRequestHandler):
         self.log = logging.getLogger("qmemman.daemon.reqhandler")
 
         got_lock = False
+        # memory was freed for a new domain, which the client may have
+        # created by now
+        got_memory = False
         try:
             # self.request is the TCP socket connected to the client
             while True:
@@ -197,7 +254,7 @@ class QMemmanReqHandler(socketserver.BaseRequestHandler):
                 self.log.debug("data=%r", self.data)
                 if len(self.data) == 0:
                     self.log.info("client disconnected, resuming membalance")
-                    if got_lock:
+                    if got_memory:
                         global force_refresh_domain_list
                         force_refresh_domain_list = True
                     return
@@ -220,6 +277,7 @@ class QMemmanReqHandler(socketserver.BaseRequestHandler):
                     memory = int(data_args[0])
                     if system_state.do_balloon(memory):
                         resp = "OK"
+                        got_memory = True
                 elif ":" in data_args[0]:
                     resp = "FAIL"
                     dom_memset = {
```

## 3. Tests (UNIT, THREAD)

New tests in the upstream layout (`qubes/tests/qmemman.py`, already in `qubes.tests` `load_tests`). They
import `systemstate`/`qmemmand` with empty stub modules when the Xen bindings are missing (CI) and remove
the stubs again; `FakeXen` replaces xc/xs; round 2 adds `FakeWatchHandle`/`FakeRequest` so the real
`XSWatcher` and `QMemmanReqHandler` run against a real `SystemState` with a manual timer (`TC_40`).

| test | checks | fails on |
|---|---|---|
| `TC_10 test_000/001` | rounding residual and unassignable free memory are not significant | upstream |
| `TC_10 test_002/003` | assignable free memory and a big transfer are still significant | (guards) |
| `TC_20 test_000` | surplus balance rate limited; deadline not moved by later updates; timer run applies it | upstream |
| `TC_20 test_001-003` | below-pref qube, `total_available_mem ≤ 0`, low Xen free: applied at once | (guards) |
| `TC_20 test_004` | aborted balance (stuck donor) is continued by the timer | upstream |
| `TC_20 test_005` (r2) | a qube that grew > 300 MiB since the last balance is topped up at once, 250 MiB is not | upstream, **v1** |
| `TC_20 test_006` (r2) | a new qube's first report (not urgent) is balanced at once, its next report is rate limited | upstream, **v1** |
| `TC_20 test_007` (r3) | a qube capped at 1200 MiB that already got it reports +301 MiB five times: the other qubes' surplus balance stays postponed | upstream, **round 2** |
| `TC_20 test_008` (r3) | growth above maxmem does not count, real growth below maxmem still does | upstream, v1, **round 2** |
| `TC_20 test_009` (r3) | a qube whose target already is its maxmem does not trigger the growth bypass | upstream, v1, **round 2** |
| `TC_20 test_010/011` | avail file current after a skipped / postponed balance | upstream |
| `TC_20 test_012-014` (r2) | avail file exact after an applied balance (v1: 1.55 GiB too low), written on the abort path, not rewritten when unchanged | upstream, **v1** |
| `TC_30 test_000/001/002/010` | one pending timer; timer runs `do_balance()`; waits while a new domain is unknown; `meminfo_changed()` arms the timer | upstream |
| `TC_30 test_003/004/020` (r2) | stale flag cleared and balanced; failed `Timer.start()` not fatal; handler sets the flag only after memory for a new domain | upstream, **v1** |
| `TC_30 test_005` (r3) | `has_unknown_domains()` raising in the timer: lock released, no balance, retried after the interval with a new timer | upstream, **round 2** |
| `TC_40 test_000-002` (r2) | real watcher + handler: memory freed by `set_mem` + kill is handed out within the interval with no timer left (v1: stranded); failed start; new domain known only after `@introduceDomain` | upstream, **v1** |

Runs on clean `git archive` trees with the final test file (round 4, inside a 4 GiB memory-limited scope;
`results/round4/unit-fix-commit.txt`, `runners-lint.txt`; same counts as with the round-3 file):
```
                          main                         release4.3
upstream + new tests      25 failed, 12 passed         25 failed, 12 passed
v1 code + new tests       13 failed, 24 passed         13 failed, 24 passed
round-2 code + new tests   4 failed, 33 passed          4 failed, 33 passed   (the 4 round-3 tests)
final (9d4b0bee)          37 passed                    37 passed (e81ca7e3)
series tip                42 passed                    42 passed   python3 -m unittest: OK; qubes.tests.run: Ran 42 tests ... OK
```
Each fixup was checked the same way before it was committed (`results/round2/fixup{1..5}-*.txt`,
`results/round3/fixups-r3-prepost.txt`: its new tests fail on the previous round's commit and the whole file
passes). black 26.12 `-l 80` and pylint (repo `.pylintrc`) 10.00/10 on the five changed files of the
series, both branches; mypy (CI flags) reports only an existing error in `qubes/vm/dispvm.py:773`, the same
on unmodified upstream (`results/round3/lint.txt`). The CI's pinned black/pylint versions were not used.
The 7 original qmemman tests pass everywhere.

**Test guard (round 4) and the 05:15 UTC host OOM.** The round-3 Fable verifier ran mutations of the
round-3 lines. With the mutant that removes the "try later" assignment in `deferred_balance()`, its test
run did not end (Fable: no result within its 300 s timeout). According to the coordinator that mutation
loop caused the AWS host's out-of-memory event at 05:15 UTC. The host's kernel log shows a global OOM
started by a `python3` process at 05:15:10 that killed `qemu-system-x86` (pid 1502412, 25 GB resident:
the nested Qubes lab VM, which is why Fable found lab dom0 unreachable at 05:16; a new lab VM has been
running since about 05:24), then `python3` processes of 41 GB at 05:17:28 and 05:21:33. Cause, reproduced
here: `TC_40.run_timers()` runs timers while one is due; the mutant re-arms a waiting timer with its old
due time, so the loop never ends, and the fake clock is a `unittest.mock.Mock` that records every call,
so the test process grows without bound. **Guard:** `run_timers()` now fails the test after 100 timer
runs in one call (legitimate calls need at most about 15). Test only, no behaviour change. Checked inside
`systemd-run --user --scope -p MemoryMax=512M -p MemorySwapMax=0` (`results/round4/guard-check.txt`, round-3
fix tree and both final series tips):
```
real code, old or guarded test file           all pass (37 / 42)
mutant, old test file                         killed by the scope's 512 MiB limit after 4.2-4.6 s
mutant, guarded test file                     ends after 1.6-3.5 s: TC_30 test_002, test_005, TC_40 test_002 fail
```
Those three kills were confined to their scopes (kernel: `CONSTRAINT_MEMCG`, about 509 MiB each); there was
no global OOM after 05:21. All round-4 test runs used such a scope (4 GiB for the per-commit runs).

**Real threads, real clock** (`sim/timer_realthread.py`, `results/round3/timer-realthread.txt`), on the
final and series trees, main and release4.3: timer fires once from another thread with `GLOBAL_LOCK` held;
does not balance while a new domain is unknown and balances 0.6 s later once it is known; clears a stale
flag and balances at the due time; waits while another thread holds the lock; recovers from a failed
`Timer.start()`; **case 5 (round 3)** `has_unknown_domains()` raising once: the lock is free, the error is
logged ("Deferred balance failed"), and the balance runs at the retry 0.6 s later — **PASS**. The round-2
tree fails case 5 (the exception leaves the timer thread, nothing retries), the v1 tree fails several cases.
Fable's round-1 reproducers re-run on the round-3 trees (`results/round3/adv_round1_reproducers.txt`):
timer global `None` after a failed start; 5 s without meminfo events after a VM start → 1 timer run and the
balance applied (v1: 11 timer threads, 0 writes); avail file after an applied balance: error **+0 MiB**
(v1: −1082 MiB). Fable's round-2 paths (`results/round3/adv_h_unknown.txt`): H1–H5 unchanged from round 2;
H6 (hypercall fails in the timer) now "timer survived" and the balance is applied 5 s later without
waiting for an event (round 2: exception out of the timer thread).

## 4. Replays, growth model and stress cases (MODEL)

Harness: `sim/sim.py` (round 2: real `XSWatcher`, `QMemmanReqHandler` and timer of each variant),
`sim/replay11121.py`, `sim/replay_rh.py`, `sim/stress.py`, `sim/starvation.py` (Fable's growth cases and
seeds), variants built by `sim/mkvariants.py` from git refs (`base` = main, `fixA` = significance change
only, `v1` = `be9ed466`, `final` = `755bee58` (round 3; round 4 changed no code, so the model results
below are those of round 3), `series` = the 5-commit series; `algo.py`/`domainstate.py`
come from the clone's working tree, checked out at the series tip). Tables are generated by
`sim/tables.py` from the JSON results in `results/round3/` (round 2: `results/round2/`; every round-3 line
that differs from round 2 is named below). "memory < demand" = a qube's allocation below what it uses (it
would swap); "below pref" = its target below 1.3 × reported use.

### 4.1 #11121 debug log, open-loop replay (82 s, 1 GiB/s balloons)

| variant | rebalances | target writes (unchanged) | gross target movement | lock held | lock wait mean / p95 / max | stuck balances | timer runs | min headroom | avail file error mean / max |
|---|---|---|---|---|---|---|---|---|---|
| base | 337 (+0%) | 2696 (1274) | 179.1 GiB (+0%) | 82% | 112 / 354 / 602 ms | 0 | 0 | +133 MiB | 256 / 528 MiB |
| fixA | 336 (-0%) | 2688 (1271) | 178.7 GiB (-0%) | 82% | 111 / 352 / 602 ms | 0 | 0 | +133 MiB | 246 / 528 MiB |
| v1 N=5s | 17 (-95%) | 135 (59) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 29 / 695 MiB |
| final N=2s | 40 (-88%) | 312 (141) | 59.2 GiB (-67%) | 27% | 81 / 495 / 894 ms | 17 | 39 | +133 MiB | 0 / 7 MiB |
| final N=3s | 28 (-92%) | 218 (100) | 25.9 GiB (-86%) | 13% | 21 / 188 / 597 ms | 5 | 27 | +133 MiB | 0 / 5 MiB |
| final N=5s | 17 (-95%) | 135 (59) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 0 / 5 MiB |
| final N=10s | 9 (-97%) | 70 (33) | 7.5 GiB (-96%) | 4% | 5 / 0 / 494 ms | 1 | 8 | +133 MiB | 0 / 3 MiB |
| series N=5s | 17 (-95%) | 80 (4) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 0 / 5 MiB |

instant balloons: base 356 / 182.8 GiB; fixA 350 / 182.2 GiB; v1 N=5s 17 / 26.1 GiB; final N=2s 40 / 60.1 GiB; final N=3s 28 / 24.4 GiB; final N=5s 17 / 26.1 GiB; final N=10s 9 / 8.6 GiB; series N=5s 17 / 26.1 GiB


Round 3: every `final` row is identical to round 2. The series row has 80 target writes instead of 76:
series commit 2 now always sends a domain's first target, and the replay starts with four domains whose
first computed target equals the one read at start (in the real daemon these would have been set long
before the log window; after a qmemmand restart the first balance writes them once, as today).

The growth and first-report bypasses never trigger on this trace (final = v1 movement). The patch's cost is
in the lock-wait column: the longest single wait for `GLOBAL_LOCK` rises from 602 to 799 ms,
because one coalesced transfer can make `do_balance()` wait up to 0.5 s per acceptor for donors
(existing loop); mean wait −68 %, time held −84 %. More stuck balances at 1 GiB/s balloons (0 → 6; the
real unmodified log had 5); with slower balloons the patch has far fewer than today (Fable: 58 → 14 at
300 MiB/s). The avail-file error is now ≤ 5 MiB (v1: up to 695 MiB right after a balance).

### 4.2 User's machine (REAL-HW own-meminfo traces + matched model of the rest)

| trace | variant | busy qube target writes (own / foreign) | busy qube gross | system rebalances | system gross | min headroom | qube-s below pref-15MiB | lock wait max |
|---|---|---|---|---|---|---|---|---|
| rh-target-watch.txt | base | 184 (89 / 95) +0% | 6777 MiB +0% | 184 +0% | 32.9 GiB +0% | +213 MiB | 0.0 | 197 ms |
| rh-target-watch.txt | fixA | 116 (36 / 80) -37% | 6129 MiB -10% | 116 -37% | 29.5 GiB -10% | +186 MiB | 0.0 | 197 ms |
| rh-target-watch.txt | v1 N=5s | 24 (1 / 23) -87% | 2043 MiB -70% | 24 -87% | 14.8 GiB -55% | +96 MiB | 0.0 | 295 ms |
| rh-target-watch.txt | final N=3s | 40 (1 / 39) -78% | 3761 MiB -44% | 40 -78% | 18.7 GiB -43% | +178 MiB | 0.0 | 294 ms |
| rh-target-watch.txt | final N=5s | 25 (3 / 22) -86% | 2925 MiB -57% | 25 -86% | 17.0 GiB -48% | +149 MiB | 0.0 | 299 ms |
| rh-target-watch.txt | final N=10s | 15 (1 / 14) -92% | 2582 MiB -62% | 15 -92% | 14.1 GiB -57% | +149 MiB | 0.0 | 298 ms |
| rh-target-watch.txt | series N=5s | 24 (2 / 22) -87% | 2925 MiB -57% | 25 -86% | 17.0 GiB -48% | +149 MiB | 0.0 | 299 ms |
| rh-5min.txt | base | 294 (93 / 201) +0% | 7186 MiB +0% | 294 +0% | 50.2 GiB +0% | +0 MiB | 0.0 | 124 ms |
| rh-5min.txt | fixA | 188 (21 / 167) -36% | 5827 MiB -19% | 188 -36% | 44.4 GiB -12% | +0 MiB | 0.0 | 124 ms |
| rh-5min.txt | v1 N=5s | 59 (3 / 56) -80% | 3046 MiB -58% | 59 -80% | 27.0 GiB -46% | -29 MiB | 0.1 | 198 ms |
| rh-5min.txt | final N=3s | 93 (4 / 89) -68% | 4314 MiB -40% | 93 -68% | 32.8 GiB -35% | -29 MiB | 0.1 | 199 ms |
| rh-5min.txt | final N=5s | 59 (3 / 56) -80% | 3046 MiB -58% | 59 -80% | 27.0 GiB -46% | -29 MiB | 0.1 | 198 ms |
| rh-5min.txt | final N=10s | 30 (0 / 30) -90% | 2019 MiB -72% | 30 -90% | 21.6 GiB -57% | -11 MiB | 0.0 | 199 ms |
| rh-5min.txt | series N=5s | 56 (3 / 53) -81% | 3046 MiB -58% | 59 -80% | 27.0 GiB -46% | -29 MiB | 0.1 | 198 ms |


Model as in round 1 (busy qube = 10 % of Σpref, target/pref at trace start 1.053 / 1.015, 12 other qubes +
dom0 with calibrated synthetic activity; base reproduces the real busy-qube churn within 7–17 %). Round 2
changes little here (the bypasses trigger occasionally on the synthetic random walks): busy-qube target
writes −86 / −80 %, its gross movement −57 / −58 %. Round 3 changes only the three `rh-5min` rows above
(system gross +0.2 GiB at N = 5 s, one write less at N = 10 s); the headline figures are the same.

### 4.3 Fable's growth cases (`sim/starvation.py`, `results/round3/starvation.txt`)

One qube grows (start 40–45 s), the others oscillate, 1 GiB/s balloons, same machines and seeds as
`verify-qmemman-fix-fable/sim/mystress2-4.py`:

| case (seeds) | rebalances base / v1 / final | grower min headroom base / v1 / final | qube-s with memory < demand (max shortfall) base / v1 / final |
|---|---|---|---|
| 16G 6q +1GiB/2s (0.5 GiB/s) (6) | 1765 / 85 / 99 | +1012 / -50 / +656 MiB | 0.0 (0 MiB) / 0.0 (0 MiB) / **0.0 (0 MiB)** |
| 16G 6q +2GiB/2s (1 GiB/s) (6) | 1697 / 89 / 113 | +691 / -133 / +609 MiB | 0.0 (0 MiB) / 2.4 (70 MiB) / **0.0 (0 MiB)** |
| 16G 6q +3GiB/3s (1 GiB/s) (6) | 1713 / 93 / 134 | +691 / -133 / +609 MiB | 0.0 (0 MiB) / 6.9 (94 MiB) / **0.0 (0 MiB)** |
| 16G 6q +3GiB/6s (0.5 GiB/s) (6) | 1790 / 90 / 131 | +1008 / -65 / +656 MiB | 0.0 (0 MiB) / 0.0 (0 MiB) / **0.0 (0 MiB)** |
| 16G 6q +3GiB/1.5s (2 GiB/s) (6) | 1629 / 94 / 110 | +5 / -262 / +317 MiB | 6.8 (696 MiB) / 10.4 (1188 MiB) / **6.7 (680 MiB)** |
| 16G 10q +2GiB/1s (6) | 2832 / 185 / 194 | -1098 / -350 / -350 MiB | 10.2 (1247 MiB) / 8.0 (774 MiB) / **7.9 (730 MiB)** |
| 32G 8q +3GiB/1.5s (2 GiB/s) (6) | 2099 / 88 / 99 | -420 / -268 / +1408 MiB | 2.9 (711 MiB) / 3.5 (603 MiB) / **0.0 (0 MiB)** |
| 32G 8q +3GiB/3s (1 GiB/s) (6) | 2115 / 87 / 107 | +800 / -88 / +1567 MiB | 0.0 (0 MiB) / 0.0 (0 MiB) / **0.0 (0 MiB)** |
| 8G 5q +1GiB/1s (8) | 1633 / 404 / 404 | -353 / -349 / -349 MiB | 1.1 (39 MiB) / 1.7 (15 MiB) / **1.7 (15 MiB)** |
| 64G 24q +3GiB/1.5s (8) | 3915 / 121 / 146 | -85 / -258 / +668 MiB | 158.8 (1661 MiB) / 11.3 (941 MiB) / **4.6 (454 MiB)** |

- The round-1 regression (2.4 and 6.9 qube-s short of memory at 1 GiB/s growth where today's code has 0)
  is gone: final 0 in every case where today has 0, and **less** than today in the 2 GiB/s and large
  cases (32 GiB: 2.9 → 0; 64 GiB / 24 qubes: 158.8 → 4.6, today is stuck behind its own backlog there).
- **Exception (not hidden):** the overcommitted 8 GiB / 5-qube case (all variants spend ~100 qube-s below
  pref) has 1.7 qube-s below demand vs 1.1 today (worse in seeds 1 and 5: +0.2 qube-s at ≤ 4 MiB and
  +0.6 qube-s at ≤ 15 MiB; better in seed 2: 39 MiB → 0); worst shortfall 15 vs 39 MiB. The significance
  change alone matches today; the rate limit causes it (N = 2 s removes it, N = 10 s worsens it); it is
  not the modelled balloon retry backoff (identical with backoff disabled,
  `results/round2/starvation-8g-backoff.txt`): the grower grows exactly as fast as the modelled balloon,
  so a target raised a little later is never caught up. Only a 150 MiB growth threshold closes it, which
  halves the #11121 gain. So "never shorter of memory than today" holds in 9 of these 10 cases, not in
  general; in the remaining one the extra shortfall is ≤ 15 MiB for ≤ 0.6 s per run.
- **Second known exception (Fable r3, not in these 10 cases):** maxmem raised from 1500 to 8000 MiB at the
  moment a 1 GiB/s growth starts. The qube sits at its old maxmem with about 700 MiB of headroom; today's
  code rebalances at its first report, the patch waits for 300 MiB of growth, and in the model the balloon
  (1000 MiB/s) then never catches up with the growth (1024 MiB/s) until the ramp ends: 0 → 2.5 s per run
  short of memory by up to 240 MiB. The realistic variant (maxmem raised because the qube is already
  short) equals today (19.4 against 19.5). Same in rounds 2 and 3.
- Round 3 (maxmem clamp and guard): the shortage columns are identical to round 2 in all 10 cases, digit
  for digit; only the rebalance count of the final/series variants drops in the three cases where the
  grower reaches its maxmem (32 GiB: 106 → 99 and 126 → 107; 64 GiB: 156 → 146).

### 4.4 Synthetic stress cases: base → v1 → final (N = 5 s; N = 3/10 s and the series in `results/round3/stress.txt`)

| case | rebalances | gross movement | lock held | lock wait max | min headroom | qube-s below pref-15MiB | qube-s memory < demand | extra |
|---|---|---|---|---|---|---|---|---|
| grow+1GiB/2s 32G | 404 -> 14 -> 16 | 192.2 -> 21.0 -> 25.3 GiB | 100% -> 9% -> 10% | 601 -> 995 -> 994 ms | +925 -> +742 -> +894 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib 1146 -> 742 -> 1605 |
| grow+1GiB/2s 16G | 481 -> 22 -> 22 | 121.1 -> 18.1 -> 18.1 GiB | 89% -> 8% -> 8% | 296 -> 696 -> 696 ms | -59 -> -43 -> -43 MiB | 1.0 -> 0.6 -> 0.6 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib -59 -> -33 -> -33 |
| grow+1GiB/2s 16G tight | 468 -> 105 -> 105 | 103.9 -> 38.8 -> 38.8 GiB | 79% -> 23% -> 23% | 202 -> 299 -> 299 ms | -123 -> -131 -> -131 MiB | 7.5 -> 9.7 -> 9.7 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib -8 -> -59 -> -59 |
| vmstart 16G | 313 -> 12 -> 12 | 80.5 -> 9.0 -> 9.0 GiB | 83% -> 7% -> 7% | 396 -> 402 -> 402 ms | -45 -> -45 -> -45 MiB | 0.4 -> 0.6 -> 0.6 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.1 -> 0.1 -> 0.1; deferred False -> True -> True |
| vmstart 1000M tight | 290 -> 21 -> 22 | 65.3 -> 11.7 -> 11.4 GiB | 71% -> 10% -> 9% | 598 -> 593 -> 599 ms | -38 -> -58 -> -57 MiB | 0.6 -> 1.0 -> 0.6 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.2 -> 0.2 -> 0.2; deferred False -> True -> True |
| vmstart 2500M tight | 292 -> 10 -> 10 | 65.8 -> 5.4 -> 5.4 GiB | 70% -> 4% -> 4% | 202 -> 199 -> 199 ms | +40 -> +40 -> +40 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | vm_ok False -> False -> False; balloon_s 0.0 -> 0.0 -> 0.0; deferred False -> True -> True |
| low-mem 16G/10q | 854 -> 47 -> 47 | 197.0 -> 34.7 -> 34.7 GiB | 86% -> 9% -> 9% | 202 -> 201 -> 201 ms | -36 -> -32 -> -32 MiB | 0.7 -> 1.2 -> 1.2 | 0.0 -> 0.0 -> 0.0 |  |
| 30 qubes 64G | 938 -> 24 -> 24 | 320.8 -> 43.9 -> 43.9 GiB | 100% -> 7% -> 7% | 302 -> 300 -> 300 ms | +192 -> +191 -> +191 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 |  |
| all at maxmem 64G | 775 -> 0 -> 0 | 0.0 -> 0.0 -> 0.0 GiB | 1% -> 1% -> 1% | 2 -> 2 -> 2 ms | +1796 -> +1796 -> +1796 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 |  |
| busy writer 16G | 537 -> 11 -> 11 | 193.6 -> 5.7 -> 5.7 GiB | 53% -> 7% -> 7% | 1102 -> 1102 -> 1102 ms | +516 -> +516 -> +516 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | delay_s 0.12 -> 0.71 -> 0.71 |
| shutdown+start 16G | 271 -> 12 -> 12 | 82.0 -> 10.2 -> 10.2 GiB | 67% -> 6% -> 6% | 401 -> 401 -> 401 ms | -6 -> -6 -> -6 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.1 -> 0.1 -> 0.1; redistribute_delay_s 0.0 -> 0.15 -> 0.15 |
| quiet set_mem+kill | 2 -> 1 -> 2 | 4.8 -> 2.0 -> 4.8 GiB | 5% -> 5% -> 5% | 3000 -> 3000 -> 3000 ms | +1796 -> +1796 -> +1796 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | freed_assigned_after_s 3.51 -> None -> 5.11; xen_free_at_end_mib 93 -> 3014 -> 93; timers 0 -> 10 -> 1 |
| quiet failed start | 2 -> 1 -> 2 | 4.0 -> 2.0 -> 4.0 GiB | 1% -> 1% -> 2% | 500 -> 500 -> 500 ms | +1591 -> +1622 -> +1622 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | freed_assigned_after_s None -> None -> 5.61; xen_free_at_end_mib 1114 -> 1123 -> 70; timers 0 -> 10 -> 2 |
| new qube in interval | 235 -> 10 -> 11 | 79.4 -> 6.9 -> 7.5 GiB | 72% -> 6% -> 7% | 401 -> 402 -> 402 ms | +72 -> +72 -> +72 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | expanded_after_first_meminfo_s -0.05 -> 0.72 -> -0.07 |

- New quiet-desktop cases (no meminfo after start-up, the reviewers' scenarios): **set_mem + kill** inside
  an interval — v1 never hands out the freed 3 GiB and starts a timer thread every 5 s; final hands it out
  after 5.1 s (today 3.5 s, i.e. the ballooning time) with 1 timer. **Failed start** with a balance
  postponed — final hands out the memory after 5.6 s; v1 and today leave it free until the next meminfo
  update. **New qube in interval** — expanded at its first report as today (v1: 0.72 s later; up to 5 s).
- The longest lock wait rises in the growth cases (32 GiB: 601 → 994 ms, round 2 1099 ms; 16 GiB:
  296 → 696 ms); equal elsewhere. Round 3 changes only the 32 GiB growth row (one rebalance less). The 3000 ms in the quiet `set_mem` case is the existing `do_balloon_dom()` hold, the same on
  base.
- VM starts succeed or fail exactly as today with the same `do_balloon` time, also while a balance is
  postponed.

### 4.5 Hostile meminfo writers (round 3; Fable's harness and a rebuilt Gemini case)

Fable's `verify-qmemman-fix-fable-r2/adv/adv_g_counter.py` (real `SystemState`, `XSWatcher` and timer;
fake Xen and clock): 16 GiB, dom0 + 4 honest qubes changing by 30–80 MiB about once a second, one hostile
qube writing `memory/meminfo` 10 times a second for 60 s. Applied balances per minute, mean over seeds 1–6
(`results/round3/adv_g_counter.txt`, `adv_g_counter-summary.txt`):

| hostile qube does | today | round 2 | round 3 (fix and series) |
|---|---|---|---|
| nothing | 131.3 | 12.7 | 12.7 |
| counter, **one qube**: qube 9 (maxmem 1000 MiB) writes a number 301 MiB larger each time | 131.2 | 123.0 | **12.7** |
| counter + qube 8 (maxmem 4000 MiB) alternating 500 / 2500 MiB | 222.7 | 215.7 | **23.3** |
| qube 8 alternating only | 223.0 | 23.3 | 23.3 |
| qube 8 alternating invalid / valid values (first-report bypass) | 220.2 | 32.0 | 32.0 |
| sawtooth: qube 8 +301 MiB per report up to its maxmem, then back to 300 MiB | 242.8 | 56.2 | **31.7** (19–44) |

Gross target movement follows the same pattern (counter: 30.4 / 29.8 / 10.7 GiB).

Gemini's case, rebuilt with the same harness (`sim/adv_capped_steps.py`, `results/round3/adv_capped_steps.txt`;
Gemini's own script was deleted): 32 GiB, qube 3 (maxmem 4000 MiB) already has a 4000 MiB target and steps
its reported use from 305 to 3050 MiB in nine +305 MiB steps at 10 Hz. Balances applied during the steps:
today 9, round 2 9, **round 3 1** (+1 by the timer 5 s later). All variants end with the same targets
(qube 1 4072 → 7238 MiB, qube 2 20510 → 17338 MiB). Gemini measured 8 for round 2 with its setup.

What remains for **one** qube: if its target is below its maxmem and it really reports 300 MiB more
each time, it still forces balances, at most about (maxmem / 1.3) / 300 MiB per 5 s window (Gemini's
bound; sawtooth row: 0.5 per second against 4 per second today). That is the growth bypass doing its job:
it cannot tell such a qube from one that grows fast for real. Round 3 is not better than round 2 in every
one-qube trace (Fable r3 `stair` mode: 41.7 → 49.0 per minute, today 234.7).

**Two cooperating qubes (Fable r3, `verify-qmemman-fix-fable-r3`, `adv_l_r3.py`; MODEL) still switch the
rate limit off.** The growth baseline is renewed at every applied balance. One qube cannot use that: after
its rise is applied it has to drop and wait for the next balance. Two qubes can: A rises (applied; B is
recorded low), A drops, B rises (applied; A is recorded low), and so on, without using real memory or a
large maxmem. Applied balances per minute, 10 reports per second, mean of 6 seeds:

| pattern | today | round 2 | round 3 |
|---|---|---|---|
| one qube alternating (`osc1`) | 148.8 | 17.7 | 17.7 |
| two qubes, 2000 MiB steps (`osc2`) | 148.8 | 86.8 | 86.8 |
| two qubes, 301 MiB steps (`osc2-small`; every rise goes through) | 201.8 | 170.7 | 170.7 |

At 50 reports per second (3 seeds), round 3 applies **more balances than today**, because each of its
balances is shorter (only the two attackers move), so more fit into a minute; the honest qubes' targets
moved about as little as with no attacker:

| 50 reports/s | applied per minute | honest qubes' targets moved | attackers' own targets moved |
|---|---|---|---|
| today, no attacker | 117–147 | 23–28 GiB | |
| today, two qubes | 228–233 | 124–128 GiB | 157–164 GiB |
| round 3, no attacker | 12–13 | 7–10 GiB | |
| round 3, two qubes | 387–397 | 9–11 GiB | 577–600 GiB |

So for two or more cooperating qubes the only limit on the number of balances is how fast qmemmand can
balance. Not a round-3 regression (round 2 gives the same numbers), and the other qubes are disturbed far
less than today; but the patch gives no bound on the balance count against cooperating hostile qubes.

## 5. Live lab test (LAB-LIVE, counts only; round-1 code)

**Authorization:** stopping `qubes-qmemman` in the shared lab dom0 for this test was explicitly authorized
by the coordinator's task for this area ("Live lab test … allowed ONLY like this: … `systemctl stop
qubes-qmemman` … for at most 15 minutes, with a shell trap that ALWAYS kills it and runs `systemctl start
qubes-qmemman` afterwards"), which overrides the general "do not restart dom0 services" rule of
`BRIEF.md` for this one procedure. It was done exactly so (6 min 28 s, trap + detached fail-safe +
restore, `is-active` = active afterwards); it is not a breach. Other sessions' qubes running in that
window were balanced by the patched daemon (the lab then had every balanced qube at maxmem, so the only
difference they saw was the absence of identical target rewrites).

The round-2 and round-3 changes were **not** re-run live (not essential: the lab regime does not exercise
the growth/first-report bypasses, the stale-flag path or the timer; they are covered by §3 and §4, and the
coordinator asked not to repeat the swap unless essential). The meminfo overflow of series commit 5 was not
tried in the lab on purpose: it would stop memory balancing for every session sharing it.

Procedure: dom0 files untouched — `/usr/lib/python3.13/site-packages/qubes` copied to
`dom0:/tmp/qmm-live/overlay/` with only `qmemman/systemstate.py` + `tools/qmemmand.py` replaced by the
release4.3 v1 versions (`diff -rq`: exactly those 2 files; installed files byte-identical to release4.3
16d5a73 by sha256). `run-patched.sh`: detached fail-safe `sleep 860; systemctl start qubes-qmemman`,
`systemctl stop qubes-qmemman`, `PYTHONPATH=overlay timeout -k 5 840 python3 /usr/bin/qmemmand -f -c
qmemman-info.conf` (the unit's entry point; config identical except `log-level = 20`), trap on
EXIT/INT/TERM/HUP that kills it and starts the service. Throwaway qubes `pb-qmm-1` (fedora-44-xfce,
memory 400, maxmem 2000, no netvm) and, during the patched run only, `pb-qmm-2`; both removed, dom0
`/tmp/qmm-live` removed. Workload in `pb-qmm-1`: seeded allocate/touch 40–120 MiB, hold 0.5–2 s, free,
wait 0.5–2 s (119 cycles / 300 s). Read-only dom0 monitor: xenstore watch on `/local/domain` counting
`memory/target`, `static-max`, `meminfo` writes, avail-file mtime at 4 Hz. Raw data:
`qmemman-fix/live/lab-20261208/{stock1,patched,stock2}/`.

**Lab regime:** Xen had 6–7.8 GiB free and every balanced qube sat at its maxmem, so the live run shows
dom0-mgmt finding 2 (identical rewrites) and the significance change, not the moving-target churn; the
rate limiter and the real timer did not run live (Fable: 328 balance decisions, 11 mem-set lines, no
postponed balance, no timer run).

| 305 s window | stock (A1) | **patched v1 (B)** | stock (A2) |
|---|---|---|---|
| `memory/target` writes, all domains (values changed) | 1667 (0) | **0 (0)** | 1562 (1: another session's qube starting) |
| per balanced qube | 277 | **0** | 293 |
| `static-max` writes | 1390 | **0** | 1269 |
| meminfo updates (pb-qmm-1) | 275 (259) | 291 (266) | 294 (263) |
| `qmemman-avail-mem` rewrites | 261 | 272 | 262 |
| qmemmand CPU (lab, inflated) | 0.59 s | 0.50 s | 0.63 s |
| `xen-balloon` ticks in pb-qmm-1 | +1 | +0 | +0 |

During the patched run `qvm-start pb-qmm-2` succeeded (`do_balloon(439058432)` in the daemon log), it got
its 1500 MiB at its first report, `qvm-shutdown`/`qvm-remove` worked; 0 errors. Versions: qubes-core-dom0
4.3.53, xen 4.19.6-6; template qubes-core-agent 4.3.48, qubes-utils 4.3.19, kernel 6.18.64,
`scrub_pages=1`. Lab-wide "latest + security-testing" freshness not re-verified (no dom0 updates allowed);
qubes-core-dom0 4.3.53 is the current release4.3 tip.

## 6. Security argument (no invariant broken; hostile-qube statements corrected in rounds 3 and 4)

- **Invariant 1 (qube data untrusted):** the only qube-controlled input is still `memory/meminfo`, parsed
  by the digits-only `sanitize_and_parse_meminfo()`, unchanged by the fix; series commit 5 only makes it
  stricter (values above 2^40 KiB rejected). No new parsing, key, watch, grant or privilege. The growth
  bypass now bounds the reported value by the qube's maxmem before using it (round 3). `memory/target`, `static-max`, `hotplug-max` are dom0-owned (`(n0,r<domid>)`). The timer runs
  only dom0 code under the existing `GLOBAL_LOCK` and uses `system_state`'s own handles, as the request
  handler already does; `has_unknown_domains()` reads Xen's domain list (dom0 data).
- **Invariant 2 (no disabled feature, no new channel):** scrubbing untouched (fewer balloon cycles = less
  scrubbing work, not less scrubbing). A qube's target already follows the other qubes' usage. With the
  patch, surplus redistribution is coarser and rarer (≤ 1 per 5 s instead of ~4 per second on #11121).
  *Nuance 1 (Fable):* the existing immediate signal remains for urgent changes — a qube that grows below
  its pref (or > 300 MiB, or a newly started qube) still moves everyone's target at once, exactly as today;
  the channel is slowed, not removed. *Nuance 2 (Fable):* one small new inference — a target change less
  than 5 s after the previous one now tells a qube that some qube was short of memory, grew by more than
  300 MiB (below its maxmem), had just started, or memory is short. The size of other qubes' changes already leaks today, so
  this adds a label, not a channel; it is not a weakening.
- **What hostile qubes can and cannot do:** a qube cannot keep others' surplus postponed (fixed
  leading-edge due time; stress "busy writer": 0.71 s ≤ 5 s), and reporting high use gets a qube up to its
  maxmem, as today. The number of balances is bounded for **one** qube (below). It is **not** bounded for
  two or more cooperating qubes: taking turns, they get every rise applied at once, and at 50 reports per
  second Fable measured more applied balances per minute than today's code (387–397 against 228–233)
  while the honest qubes' targets moved 9–11 GiB against 124–128 GiB today (§4.5). The round-3 sentence
  that the balance count stayed at or below today's in every hostile run is withdrawn.
- **Corrected in round 3 — can one qube switch the rate limit off?** Round 2 said "a capped qube's reports
  do not change any target, so its requests stay insignificant". That was wrong as a statement about the
  rate limit (Fable correction 1, Gemini 3): its *own* requests stay insignificant, but the growth bypass
  compared the raw reported value, so a qube writing ever larger numbers kept "some qube grew by more than
  300 MiB" true and let *every other qube's* surplus rebalance through at once (13 → 122 balances per
  minute in Fable's run, today 131). Gemini also showed that a qube whose target already is its maxmem can
  still shift memory between two other qubes while its `pref` rises towards maxmem. Round 3 counts growth
  only up to maxmem and ignores qubes that already hold their maxmem: the counter now gives 12.7 balances
  per minute, the same as with no attacker, and Gemini's case 1 instead of 9 (§4.5). What **one** qube can
  still do is report real-looking growth below its maxmem: at most about (maxmem / 1.3) / 300 MiB extra
  balances per 5 s window. That bound holds for one qube only (round 4, Fable r3): two qubes taking turns
  have every rise applied, see the previous point. The first-report bypass works at most once per applied
  balance.
  **The rate limit is a performance measure, not a defence:** the patch must not be described as reducing
  the cross-qube signal a hostile qube can produce (Fable), only as not increasing it.
- **Starvation:** urgent paths unchanged and tested; `do_balloon` unchanged (same results in all VM-start
  cases); growth model: never shorter of memory than today in 9 of the implementer's 10 cases, with two
  known exceptions (§4.3): an overcommitted case slightly longer at smaller amounts, and a qube with about
  700 MiB of headroom whose maxmem is raised exactly when it starts growing at 1 GiB/s (2.5 s short by up
  to 240 MiB; the realistic variant equals today).
- **Xen memory limit (series commit 2, round 3):** commit 2 skipped `mem_set()` whenever the target was
  unchanged, which could skip the very first call for a new qube and with it the Xen limit
  (`domain_setmaxmem`, the limit that stops a qube ignoring its balloon target). It now skips only after
  qmemman has called `mem_set()` once for that domain, so every domain gets its limit from qmemman at least
  once, as today (`TC_20 test_021`; Fable's K1: 1 call, as upstream, round 2: 0). No impact had been shown
  for the round-2 behaviour either.

## 7. Regression analysis and remaining risks

1. **Surplus arrives up to 5 s later** (freed memory waits in Xen free memory, where VM starts can use it
   at once). Needs are served at once (urgent, growth > 300 MiB, first report, low memory).
2. **Longest single `GLOBAL_LOCK` hold grows** (MODEL: #11121 602 → 799 ms, 32 GiB growth 601 → 994 ms,
   16 GiB growth 296 → 696 ms): a coalesced transfer can make the existing wait loop sleep up to 0.5 s per
   acceptor. Mean wait and total lock time drop by 68–95 %. No cheap mitigation without changing the wait
   loop's semantics was found; documented as a cost.
3. **Overcommitted machines:** in the 8 GiB / 5-qube case a growing qube is short of memory slightly longer
   than today (1.7 vs 1.1 qube-s per 8 runs, ≤ 15 MiB). **Little headroom, fast growth (Fable r3):** a qube
   with about 700 MiB of headroom that starts growing at 1 GiB/s (maxmem raised at that moment) is short
   for 2.5 s by up to 240 MiB, where today's code is not; the realistic variant equals today. Tight machines with spare memory (16 GiB, T/P
   1.08–1.2) spend a little more time a few tens of MiB under their preferred memory (+2.2 qube-s per
   70 s in the tight growth case), never below their use.
4. **Stuck balances** more frequent at 1 GiB/s balloons (0 → 6 per 82 s on #11121), far fewer than today
   with slower balloons; the rest of an aborted balance now follows ≤ 5 s later.
5. **Threads:** at most one pending `threading.Timer`, ≤ 1 start per applied/postponed balance window; a
   failed start is logged and retried at the next event (round 2); a failing `has_unknown_domains()` is
   logged and retried every 5 s (round 3; if the hypercall kept failing, every `do_balance()` would fail
   too, so the timer would only add one log entry per 5 s); a failure inside `do_balance()` in the timer is
   logged and not retried, the balance waits for the next event (Fable r3).
5b. **Residual, not changed (Fable 1a, low):** while the refresh flag is set and Xen keeps a non-dying
   domain that qmemman does not know, the timer retries every 5 s without balancing until the next domain
   or meminfo event (Fable's H4: 60 timer runs in 300 s, unchanged in round 3). Both reviewers found no
   normal Qubes 4.3 state in which this lasts (stubdomains and dom0 are known; a domain being destroyed
   ends with `@releaseDomain`). A retry cap (Fable) or a xenstore `domid` check in `has_unknown_domains()`
   (Gemini) would bound it; neither was asked for in round 3, so neither was added.
6. **Avail file:** now exact after balances; one extra `refresh_mem_actual()` (one hypercall + 1–2
   xenstore reads per domain) after each applied balance, i.e. ≤ 1 per 5 s in steady state.
7. **Significance in deficit:** when `xenfree` is below its equilibrium the new term also counts restoring
   the 0.1 % margin (rare). Non-urgent decisions evaluate urgency twice and `mem_info()` up to three times
   (negligible, not the minimal form; Fable).
8. **Not verified:** no run on real hardware; the user's-machine model is a matched model of an invisible
   dom0; the moving-target regime, the bypasses and the timer never ran live; #11121's cause is unknown
   upstream and the replay is open-loop; 5 s and 300 MiB are judgement calls that maintainers may prefer to
   expose in `qmemman.conf`.

## 8. Stacking with dom0-mgmt 0001–0003 and the combined series

Recommended order (both reviewers): **this fix first**, then dom0-mgmt **0001** (skip unchanged targets)
rebased on it, then **0002** (static-max read) and **0003** (request socket), and last the separate
robustness fix (commit 5). 0001 is still useful: 55 of the 135 target writes left on #11121 rewrite an
unchanged value (series: 135 → 80). The original dom0-mgmt 0001 file does not `git apply` on top of the fix
(context next to the new avail-file call) but `git am -3` merges it cleanly on main and release4.3;
dom0-mgmt's `work/tests/test_qmemman_noop.py` asserts the old all-at-maxmem significance and fails when
stacked — the series uses a mixed fixture instead. dom0-mgmt's R4.3-only `get_power_state` patch is
independent of all of this.

Combined series, each commit with its own upstream-layout test, both branches
(`qmemman-fix/series-main/`, `qmemman-fix/series-release4.3/`, also in
`patches/qubes-core-admin/qmemman-churn/`). `git am` of each directory onto fresh shallow GitHub clones of
main (73933dd) and release4.3 (16d5a73) gives trees identical to the branch tips; the change and the
message of every commit are identical on both branches (`results/round4/git-am.txt`):

| # | main / release4.3 | commit | its test | parent + test → commit |
|---|---|---|---|---|
| 1 | `9d4b0bee` / `e81ca7e3` | qmemman: do not re-balance surplus memory on every meminfo update | 30 tests (§3) | 25 failed → 37 passed |
| 2 | `102f8f33` / `940e2583` | qmemman: do not re-send unchanged memory targets | `TC_20 test_020` (capped qube inside an applied balance is not rewritten); `test_021` (round 3: a new domain whose first target equals the libxl one still gets its target and Xen limit; fails on the round-2 commit 2, passes on commit 1) | 1 failed → 39 passed |
| 3 | `d34c28f0` / `daa6d551` | qmemman: read static-max only when hotplug-max is absent | `TC_20 test_030` | 1 failed → 40 passed |
| 4 | `db99de02` / `a228487b` | qmemmand: do not wake up every 0.5s to check for a shutdown request (`serve_requests()`: `handle_request()` loop, no undocumented `poll_interval=None`) | `TC_50 test_000` (≤ 1 wakeup in 1.5 s, still answers; the same test with `serve_forever()` wakes 3 times) | 1 failed → 41 passed |
| 5 | `0909d464` / `e82e6399` | qmemman: ignore meminfo values too large to be a memory size (**robustness fix of existing code, not part of the performance change**) | `TC_00 test_001` (a 400-digit value: `balance()` / `balloon()` must not raise and must ignore it; 2^40 KiB accepted, 2^40 + 1 rejected) | 1 failed (`OverflowError`) → 42 passed |

(`results/round4/series-per-commit.txt`, run inside `systemd-run --user --scope -p MemoryMax=4G
-p MemorySwapMax=0`; round-2 `series4-before-serve_forever.txt` still applies.)

**Commit 5, the existing meminfo overflow (Fable side observation 6).** `sanitize_and_parse_meminfo()`
accepts a string of digits of any length, and a few hundred digits written by a qube to its own
`memory/meminfo` are enough: `pref_mem()` multiplies the value by 1.3, which raises `OverflowError` once it
does not fit in a float (about 306 digits of KiB; how many digits xenstored accepts was not verified).
Round 4 corrects the commit message, which said "a few thousand digits" (Fable r3). On unmodified
upstream main and release4.3 the new test fails with exactly that error (`algo.py:56`), and a one-off check
shows both `balance()` and `balloon()` raising (`results/round3/c5-upstream.txt`). Fable's model
(`adv_k_misc.py`, `results/round3/adv_k_misc.txt`; real modules, fake Xen) shows the consequence for the
daemon: while the value is there, every `do_balance()` raises, another qube's growth gets no target change,
and a `request_mem` that needs ballooning gets no answer; with commit 5 the value is ignored, the other
qube gets its targets and the request is answered (FAIL there, because 12 GiB cannot be freed in that
16 GiB model). The fix treats values above 2^40 KiB (1 PiB) like any other invalid meminfo: the qube is left
out of balancing, as a qube that reports nothing. It applies on its own (plain `git apply`) to main and
release4.3, where the new test passes. **Not demonstrated on a live system** (deliberately not tried in the
shared lab); found by code review, reproduced in a unit test and a model only. No upstream issue was found
for it (Fable). It is described as a robustness fix; no security impact is claimed (the effects above
were seen only in a unit test and a model).

## 9. Artifacts and reproduction

- Fix: `qmemman-fix/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch` (`9d4b0bee`; `git am`
  applies it alone to main and release4.3); round-1 version `qmemman-fix/v1/`; fixups
  `qmemman-fix/round2-fixups/`, `qmemman-fix/round3-fixups/` (0001–0002 for the fix, 0003–0004 `amend!`
  commits for series commit 2), `qmemman-fix/round4-fixups/` (0001 test guard and 0002 `amend!` message
  for the fix, 0003 `amend!` message for commit 5); series `qmemman-fix/series-{main,release4.3}/`
  (5 patches each). Clone
  `qmemman-fix/qubes-core-admin`: branches `perf/qmemman-churn`, `perf/qmemman-churn-r4.3`,
  `perf/qmemman-churn-dev`, `perf/qmemman-series`, `perf/qmemman-series-r4.3`, `perf/qmemman-series-dev`
  (series history: commit 2, its two `amend!` commits, 3, 4, 5; `git rebase -i --autosquash
  perf/qmemman-churn` gives the series tree and messages); tags `qmemman-fix-{v1,r2,r3,r4}` and `-r4.3`,
  `qmemman-series-{r2,r3,r4}` and `-r4.3`.
- Tests: `git archive perf/qmemman-series qubes | tar -x -C X && cd X && python3 -m pytest qubes/tests/qmemman.py`;
  per commit: `bash qmemman-fix/sim/percommit.sh <repo> origin/main perf/qmemman-series <scratch dir>`.
  Round-3 hostile-writer, H/K, round-1 reproducer and real-thread runs: `qmemman-fix/sim/round3_adv.sh`.
  Round 4 (per-commit tests in a 4 GiB scope, runners, lint, guard check, exports, `git am`):
  `qmemman-fix/sim/round4_verify_export.sh` and `qmemman-fix/sim/guard_check.sh`; results in
  `results/round4/`. Run unit tests and mutants inside a memory-limited scope, e.g.
  `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0 -- python3 -m pytest …`.
- Models: `cd qmemman-fix/sim && python3 mkvariants.py ../qubes-core-admin variants && QMM_RESULTS=../results/round3
  python3 replay11121.py qmemman2.log ../qubes-core-admin && QMM_RESULTS=... python3 replay_rh.py
  ../qubes-core-admin && QMM_RESULTS=... python3 stress.py && python3 starvation.py && python3 tables.py
  ../results/round3` (run each script in its own process; ~1.5 min). Hostile writers:
  `QTREE=<tree> python3 verify-qmemman-fix-fable-r2/adv/adv_g_counter.py <mode> <seed>` and
  `QTREE=<tree> python3 qmemman-fix/sim/adv_capped_steps.py`. Round-1 harness kept as
  `sim_round1.py`/`stress_round1.py`; results per round in `results/`, `results/round2/`, `results/round3/`.
- Real threads: `cd <tree> && PYTHONPATH=. python3 qmemman-fix/sim/timer_realthread.py` (5 cases).
- Live (round 1): `qmemman-fix/live/lab-20261208/`.
- "Is my machine affected?": inside a qube `timeout 60 xenstore-watch memory/target | wc -l` (more than a
  few per minute while idle = churn) and `awk '{print $14+$15}' /proc/$(pgrep -x xen-balloon)/stat`
  before/after; in dom0 a `xenstore-watch /local/domain` filtered on `memory/target` shows all qubes.

## 10. Required next step, and what is still open

**Required before any performance claim or upstream submission: a real-hardware A/B test** (Fable's
round-2 plan, adopted unchanged). Nobody has run any version of the patch on real hardware, and the
round-2/3 code has not run on a real Xen at all, not even in the lab.

Machine: real Qubes OS 4.3, 16–32 GiB, at least 6 running qubes with memory balancing, stock packages left
installed. Run the patched daemon from an overlay directory exactly as in the lab procedure (§5:
`PYTHONPATH` overlay with only `qmemman/systemstate.py` and `tools/qmemmand.py` replaced — plus
`qmemman/algo.py` and `qmemman/domainstate.py` when testing the series —, a trap and a detached fail-safe
that restart `qubes-qmemman`). Order stock → patched → stock, 10 minutes each, same scripted workload.

Record in each window: `memory/target` writes per qube (dom0 `xenstore-watch /local/domain`); CPU ticks of
`xen-balloon` in the busiest qube and of qmemmand; `pswpin`/`pswpout` and the lowest `MemAvailable` in
every qube; `qvm-start` time of a 400 MiB qube, 10 times; Xen free memory once a second;
`qmemman-avail-mem` against a recomputation; qmemmand debug log (count "balance postponed", timer runs,
"sleeping ntries").

| # | scenario | passes when |
|---|---|---|
| 1 | idle desktop, then a browser session in one qube | target writes and `xen-balloon` ticks clearly below both stock windows; no swap activity that stock does not have |
| 2 | one qube allocates 3 GiB at about 1 GiB/s (`stress-ng --vm 1 --vm-bytes 3G`), 6 repeats | no more `pswpout` in that qube than stock; no OOM kill |
| 3 | the same on an 8 GiB machine or with enough qubes to overcommit | not worse than stock beyond noise (the model's one exception) |
| 4 | qube shut down on a quiet system | its memory is handed out within 6 s |
| 5 | start a PVH qube, an HVM with stubdomain, a PCI qube without meminfo, during a postponed balance | each starts as fast as stock; debug log shows at most one 5 s wait and no repeating timer |
| 6 | a start that fails after memory was granted (for example a volume that fails `storage.start()`) | Xen free memory returns to the reserve within 6 s when a balance was postponed; no repeating timer either way |
| 7 | preloaded disposables (`preload-dispvm-max` 2): preload, use one, refill | same count preloaded as stock; avail file within 50 MiB of the recomputation |
| 8 | throwaway qube writes a rising number to `memory/meminfo` 10×/s | round 2: rate equals stock; **round 3: rate equals scenario 1** |
| 9 | suspend and resume; `systemctl restart qubes-qmemman` | balancing continues, no leftover timer, no traceback |
| 10 | 24 h of normal use with the debug log on | no traceback, no "Xen free … below acceptable value", timer runs ≤ 1 per 5 s |

Report only these measured numbers as the performance result; the replays and models above are not one.

How to submit (both round-3 reviews): as a **draft** PR that says the evidence is model and unit tests
only and that the real-hardware A/B above is pending; commit 5 is an independent robustness fix of
existing code and can go into its own small PR if the maintainers prefer.

Still open:
- **Review of round 4** (wording and one test guard only; the round-3 code was reviewed by Gemini and Fable,
  both "ship as a draft PR").
- **Commits are not GPG-signed** (no key on the AWS host). The submitter must sign every commit with their
  own key before a PR (§2); signing changes the hashes in this report.
- Residual timer retry in one unusual state (§7 5b) and Gemini's optional `has_unknown_domains()` xenstore
  check: not done.
- Commit 5 (meminfo overflow) was not tried on a live system (deliberately; §8).
- No PR or issue opened (as instructed).
