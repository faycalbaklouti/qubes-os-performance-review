# Adversarial verification of `notes/qmemman-fix.md` — verifier `fable` (anthropic/claude-fable-5-2)

2026-12-08. Reviewed: patch `qmemman-fix/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch`
(commit `be9ed46` on `main` 73933dd, `fd25de8` on `release4.3` 16d5a73), its tests, the simulator, the
replays and the live-lab logs. Everything I ran is under
`aws:/srv/qubes-lab/runs/perf-broad-20261208/verify-qmemman-fix-fable/` (`README.txt` there lists it).
I did not stop or restart anything in the lab dom0; dom0 access was read-only.

## Short version

The patch does what it says, showed no deadlock in 18 real-thread stress runs and no lost balance in the 6 runs with spare memory, and the
headline numbers reproduce. It is **not ready to send upstream as it is**. Four things need fixing or
restating first:

1. **The safety claim is too strong.** "No qube ever had less memory than it was using" holds only for
   the mild cases in the report. In the same simulator, a qube growing 1 GiB/s on a 16 GiB machine with
   6 qubes ends up 70–94 MiB short for 0.5–1.8 s with the patch, and never with today's code.
2. **Two small defects in the timer code** (both reproduced with the real patched module):
   one failed thread start disables the timer for good, and after a VM start the timer polls every 5 s
   without balancing until some qube writes meminfo.
3. **`qmemman-avail-mem` is still wrong right after every applied balance** (too low by the amount just
   handed out; 1082 MiB in my test) and stays wrong until the next meminfo update.
4. **The #11121 result is an open-loop replay of an issue upstream has not diagnosed.** The −95 % / −84 %
   figures say what the patch does with that recorded input, not what the machine would do.

## What I ran

| what | result | tier |
|---|---|---|
| Unit tests on clean `git archive` trees, main and release4.3 | pre-fix `10 failed, 12 passed`, post-fix `22 passed`, both branches | UNIT, re-run |
| #11121 replay (`sim/myreplay.py`) | base 337 rebalances / 2696 mem-sets / 179.1 GiB / lock 82 %; patch 17 / 135 / 29.0 GiB / 13 % | MODEL, re-run |
| User's-machine replay (`replay_rh.py`) | busy-qube target writes 184 → 24 and 294 → 59 | MODEL on REAL-HW input, re-run |
| Real threads: watcher + request handler (`do_balloon`, lock held) + real `threading.Timer` (`adv/adv_c_stress.py`, 18 runs with exception capture, 8 saved in `results/adv_c_*.txt`) | no hang, no exception, no re-entrant `do_balance`, min Xen free ≥ 53 MiB | THREAD (real patched code, fake Xen) |
| Old vs new significance on 150 000 random states (`adv/adv_e_sigfuzz.py`) | see claim 2 | MODEL |
| My own growth cases, 6–8 seeds each (`sim/mystress2-4.py`) | see claim 3 | MODEL |
| Timer failure, flag polling, avail file (`adv/adv_a`, `adv_b`, `adv_f`) | three defects reproduced | THREAD / UNIT-style |
| Stacking with `dom0-mgmt/patches` 0001–0003, both orders, both branches | see claim 8 | git + UNIT |
| Lab dom0, read-only | installed `systemstate.py`, `qmemmand.py`, `algo.py` sha256 equal to release4.3 16d5a73; `qubes-qmemman` active (MainPID 2568548 since 02:40:54), `/tmp/qmm-live` gone, no `pb-qmm-*` qube, `rpm -V` clean | LAB read-only |

Not re-run: `black`, `pylint`, `mypy` (not installed on the AWS host), `stress.py` as a whole,
`timer_realthread.py`.

## Verdict table

| # | Claim in the report | Verdict |
|---|---|---|
| 1 | Problem recap (threshold erosion, coupling, lock held 78 % in the #11121 log) | **CONFIRMED** |
| 2 | New significance test never drops a balance that matters | **CONFIRMED** |
| 3 | Urgent bypass is right; no qube starves more than today | **DOWNGRADED** — bypass logic is correct, the "no more starvation" claim is refuted by a model counter-example |
| 4 | Timer and locking are correct | **CONFIRMED-WITH-CORRECTIONS** — two defects, both minor, both easy to fix |
| 5 | `qmemman-avail-mem` "stays current" | **CONFIRMED-WITH-CORRECTIONS** — fresher than today, still wrong after each applied balance |
| 6 | Numbers: unit tests, replays, live lab | **CONFIRMED** as the stated tiers; #11121 figures need an open-loop caveat |
| 7 | Security argument | **CONFIRMED** with two nuances |
| 8 | "Independent" of dom0-mgmt patches 0001–0003 | **CONFIRMED-WITH-CORRECTIONS** — 0001 does not apply cleanly on top |
| 9 | "More stuck balances" risk | **CONFIRMED**, and less bad than stated |
| 10 | Patch hygiene (minimal, one commit, tests fail before / pass after) | **CONFIRMED** with remarks |

---

## Claim 1 — the problem. CONFIRMED

Code as cited on main 73933dd and release4.3 16d5a73 (`algo.py:109-174`, `systemstate.py` old
`is_balance_req_significant`). `sim/loganalysis.py` on the upstream log reproduces 641 wait-loop sleeps =
64.1 s of 82.3 s, and 255 of 661 repeated meminfo values. I already confirmed the mechanism in
`verify-dom0-mgmt-fable.md`.

One fact the report leaves out: **upstream has not diagnosed #11121.** The issue is titled "qmemman
constantly tries to give memory to preloaded disposables", is open and labelled `needs diagnosis`, and the
maintainers could not reproduce it on their test machine in two weeks of trying (comments 2026-11-06 to
2026-11-23). The log shows three paused preloaded disposables (doms 9287–9289). The commit message should
not suggest the cause is established; "Related to #11121" is fine, the body's "the debug log … shows" is
also fine, a claim to fix #11121 would not be.

## Claim 2 — new significance term. CONFIRMED

`systemstate.py:428-456` replaces `abs(xenfree − 50 MiB)` by the net change of the targets. I compared
old and new on 150 000 random states (2–30 qubes, 8–128 GiB, slow donors, qubes that have not ballooned
up yet, `no_progress` qubes, both regimes), after removing the urgent cases, which are identical:

```
counts {'both': 51017, 'neither': 39215, 'old_only': 5414, 'new_only': 516, 'urgent': 53838}
in old-only cases (old code balances, patch skips): max memory a qube would have gained in total 74 MiB,
  max transfer 149 MiB, ... max xenfree-50MiB 8317 MiB
```

So whenever the patch skips a balance that today's code would run, that balance would have handed out
less than 75 MiB in total. The 8 GiB case is memory nobody can take (all at maxmem), which is the point
of the fix. The specific cases asked about:

- **Qube shut down:** `@releaseDomain` → `domain_list_changed()` → `do_balance()` sees the freed memory as
  a large net change → significant → applied, or postponed at most 5 s with the timer armed
  (`qmemmand.py:181`). Not lost.
- **`do_balloon` then the VM start fails:** donors were lowered, the memory sits in Xen. Next
  `do_balance()` sees net change ≈ the request (≥ 400 MiB) → significant. Same trigger as today (a
  meminfo event), plus at most 5 s. A leftover under 75 MiB stays in Xen free memory, where a VM start
  can still use it.

## Claim 3 — urgent bypass and starvation. DOWNGRADED

**The bypass logic is correct.** `is_balance_req_urgent()` (`systemstate.py:408-427`) is the old fast
path moved unchanged. `do_balance()` (`:550-563`) computes `xenfree`, `mem_actual` and the request fresh,
checks urgency first, and `postpone_balance()` (`:458-488`) uses the same `xenfree` and `dom_dict`. With
`total_available_mem > 0` every qube's request is at least 0.999 × pref, so a postponed state can leave a
qube at most about 15 MiB + 0.1 % under its pref. `do_balloon` is untouched. dom0 gets no special
treatment in the new code and needs none.

**The claim "no more starvation than today" is wrong as a general statement.** Today a growing qube is
topped up on every meminfo update, so on a machine with spare memory it keeps a target of about twice its
use. With the patch its target stays fixed until its use reaches target / 1.3, and only then the urgent
path starts. From that point 23 % of the target is left, and the urgent balance needs about 0.6 s in the
model (donors must release first). A qube growing faster than that runs out.

Same simulator as the report, real decision code, 6 seeds (`results/mystress3.txt`, `mystress4.txt`):

| case | variant | grower's lowest headroom over pref | time with memory below demand (6 runs) | largest shortfall |
|---|---|---|---|---|
| 16 GiB, 6 qubes, +1 GiB in 2 s (0.5 GiB/s) | today | +1012 MiB | 0 | 0 |
| | patch | −50 MiB | 0 | 0 |
| 16 GiB, 6 qubes, +2 GiB in 2 s (1 GiB/s) | today | +691 MiB | 0 | 0 |
| | patch | −133 MiB | 2.4 qube-s (4 of 6 runs) | 70 MiB |
| 16 GiB, 6 qubes, +3 GiB in 3 s (1 GiB/s) | today | +691 MiB | 0 | 0 |
| | patch | −133 MiB | 6.9 qube-s (5 of 6 runs) | 94 MiB |
| 16 GiB, 6 qubes, +3 GiB in 1.5 s (2 GiB/s) | today | +7 MiB | 6.8 qube-s | 695 MiB |
| | patch | −261 MiB | 10.4 qube-s | 1188 MiB |
| 32 GiB, 8 qubes, +3 GiB in 3 s | today | +800 MiB | 0 | 0 |
| | patch | −88 MiB | 0 | 0 |

Trace of one run (`results/trace-16g6q.txt`, target MiB / demand MiB, time from growth start):

```
base: ... +2.24: 5910/3095  +2.35: 6044/3202  +2.45: 6158/3306 ...   (47 target changes, always ~1.9x demand)
full: -0.06: 2395/800   +1.62: 4286/2457   +3.02: 6130/3872          (demand passes the target before each raise)
```

The picture is mixed, not one-sided. Where today's code is stuck behind its own backlog the patch is
better: 64 GiB / 24 qubes / +3 GiB in 1.5 s gives 158.8 → 11.3 qube-s below demand, and with 200 MiB/s
balloons 22.7 → 6.7. dom0 growing 1.2 GiB in 2 s on 16 GiB never went below demand; it dipped 35–60 MiB
under its pref for 0.1 s (pref includes the 350 MiB boost). A flooding qube next to a grower made today's
code worse and the patch slightly better.

Limits of this evidence: MODEL only. The shortfall depends on the modelled balloon speed (1 GiB/s) and
the 100 ms meminfo poll. In a real qube it means a short dip into swap, not an OOM. The direction is
structural, the size is not established.

**A fix that works in the model** (my experiment, `sim/variants/growth`, not reviewed by anyone): do not
postpone when any qube's reported use grew more than 300 MiB since the last applied balance.

```
#11121 replay growth300 rebal 17 memsets 135 gross 29.0 GiB lock-busy 13% stuck 6     (identical to the patch)
16G 6q +3GiB/3s   growth300: grower min-headroom +609 MiB | memory<demand 0.00 qs
16G 6q +3GiB/1.5s growth300: memory<demand 6.60 qs (today 6.80, patch 10.40)
```

With 150 MiB instead of 300 the #11121 gain halves (38 rebalances, 64.3 GiB), so the threshold matters.
A qube cannot abuse it beyond about two forced balances per window: the baseline is reset at every
applied balance and a decrease does not count.

## Claim 4 — timer, locking, lifetime. CONFIRMED-WITH-CORRECTIONS

What holds (`qmemmand.py:57-93`):

- **No deadlock.** `GLOBAL_LOCK` is taken once per path; `deferred_balance()` takes it and calls
  `do_balance()`, which never takes it. `Timer.start()` under the lock only creates a thread.
- **No double timer, no early balance.** `deferred_balance_timer` is read and written only under the
  lock. Due times only move forward (`last_balance_time + 5` or `now + 5`), so a pending timer never
  fires later than the current due time; if it fires early it re-arms for the remainder.
- **No lost balance while events keep coming.** Every watcher path that calls `do_balance()` then calls
  `schedule_deferred_balance()`. An applied balance (urgent or not) is a full recompute, so clearing
  `deferred_balance_time` there loses nothing.
- **VM start.** The handler holds the lock until qubesd closes the socket and sets
  `force_refresh_domain_list` before releasing, so the timer cannot balance on a stale list.
- **Domain disappears before the timer fires.** Same exposure as a meminfo event today: `mem_set()`
  swallows the Xen error and may leave an empty xenstore directory, which `domain_list_changed()` already
  filters. With far fewer applied balances this happens less often than today.
- **Stop / restart.** The timer thread is a daemon thread and qmemmand has no SIGTERM handler, so the
  process just ends. After a restart `last_balance_time` is `None` and the first balance is immediate.

Real-thread stress (interval shortened to 0.5 s, 12 qubes coming and going, `do_balloon` every 0.1–0.8 s):

```
seed 11: events {'meminfo': 338, 'domlist': 17, 'balloon_ok': 19, ...}; do_balance calls by thread
  {'watcher': 354, 'Thread': 11}; applied 33; timers started 23 ran 23; min Xen free 64 MiB
  hung threads: []; exceptions: 0; after quiescence (0.15s): timer None deferred None
  pending(urgent,significant,MiB) (False, False, 1); qubes >16 MiB below pref: []
```

Six runs with spare memory all ended with nothing pending. Runs pushed into the low-memory regime ended
with qubes below pref and requests still pending, but that regime needs several balances to converge and
only meminfo events trigger them. Today's code behaves the same; the patch adds no timer there.

**Defect 4a — one failed thread start disables the timer until qmemmand restarts.**
`schedule_deferred_balance()` assigns the global before `start()` (`qmemmand.py:66-70`). If `start()`
raises, the global stays set and every later call returns at line 64.

```
schedule_deferred_balance raised: can not start new thread
deferred_balance_timer after failed start: <FailingTimer(Thread-1, initial daemon)>
1 s later, after another schedule call: writes 0 timer obj still True pending (...): (False, True, 420)
next do_balance() from an event: writes 4 pending: (False, False, 0)
```

Balancing does not stop: the next meminfo event after the window applies it, so this degrades to today's
event-driven behaviour. Unlikely in dom0, but silent and permanent. Fix: start a local `Timer`, assign
the global only after `start()` returned. In `deferred_balance()` the final `schedule_deferred_balance()`
is also outside the `try` (line 93).

**Defect 4b — after a VM start the timer polls every 5 s and does not balance.**
Only `meminfo_changed()` clears `force_refresh_domain_list` (`qmemmand.py:202-204`);
`domain_list_changed(False)` refreshes the list but leaves the flag set. If a balance is postponed when a
VM start ends, `deferred_balance()` re-arms itself every 5 s (`:79-84`) until some qube writes meminfo.

```
5.0 s (= 10 intervals) without meminfo events: timer threads run: 11 target writes: 0 pending: (False, True, 420)
after one meminfo event: writes 4 pending: (False, False, 0) timer: None deferred: None
```

Two consequences. The report's "surplus within ≤ 5 s" has an exception: a qube shuts down, its memory
is postponed, a qube without meminfo-writer (fixed-memory, PCI, HVM without agent) starts inside the
window, the system is otherwise quiet, and the freed memory stays in Xen until the next meminfo event,
where today it would have been handed out at once. And a performance patch adds a 0.2 Hz thread-spawning
poll in that state. Normally the new qube's own first meminfo write ends it within seconds. Fix: clear
the flag in `domain_list_changed()` after a successful refresh, or drop the postponed balance instead of
retrying (the next event re-evaluates it anyway).

Smaller remarks:

- `last_balance_time` is taken at the start of a balance, so a balance that waits 0.5 s for donors
  shortens the next window to 4.5 s. Harmless.
- "At most one timer thread alive" is "at most one pending": the finishing thread overlaps the next one
  briefly (max alive 2 in my runs).
- If `update_avail_mem_file()` raises on the skip path, `meminfo_changed()` never reaches
  `schedule_deferred_balance()`. Today that file write cannot fail on that path.

## Claim 5 — `qmemman-avail-mem`. CONFIRMED-WITH-CORRECTIONS

Writing the file on skipped and postponed decisions is correct and uses fresh data (`systemstate.py:560`).
The file is only read, never watched (`dvmtemplate.py:570-575`, `app.py:609-615`), so more writes cost
one tmpfs rename each.

The write after an **applied** balance (`:614`) still uses `mem_actual` from before the balance with
`xenfree` from after it, so the handed-out memory is subtracted twice:

```
after the applied balance that re-spreads a stopped qube: file 9376 MiB, true 10458 MiB, error -1082 MiB
after the next (skipped) decision: file 10458 MiB, true 10458 MiB
```

This bug exists today (same first line on unpatched main: file 6765 MiB vs 9547 MiB). The report mentions
it in §7.5 but the summary says the file "stays current". With the patch each applied balance moves more,
so the error is larger, and after a timer-run balance on a quiet system nothing corrects it until the next
meminfo event. The error is an underestimate, so `dvmtemplate.py` would preload too few disposables, never
too many. One-line fix: `self.refresh_mem_actual()` before the final `update_avail_mem_file()`. The stuck
path (`:604-608`) does not write the file at all, as today.

Preloaded disposables: `on_domain_pre_paused` (`dispvm.py:747-790`) shrinks the qube to pref, closes the
socket, and only then the qube is paused. A balance in that gap can raise its target again. That race
exists today; the patch makes it less likely and does not close it.

## Claim 6 — the numbers. CONFIRMED as stated tiers, one caveat

All headline numbers reproduce (table above). Arithmetic checks: 337 → 17 = −95 %, 179.1 → 29.0 GiB =
−84 %; live lab 277 × 6 + 5 = 1667 and 293 × 5 + 97 = 1562. The meminfo-writer model matches
`meminfo-writer.c:83-90` (30 000 kB, 15 000 kB when 1.3 × used > total, 100 ms poll); it ignores the
swap-change rule at line 100.

Corrections:

1. **The #11121 replay is open-loop.** It feeds the recorded meminfo values back at the recorded times
   whatever the patched daemon does. In the log the four qubes whose targets move report a change about
   once a second, the three qubes capped at maxmem report almost nothing, and all are described as idle.
   Between two reports of the same qube, target change and next usage change correlate weakly
   (`results/feedback-11121.txt`: r = +0.33 to +0.35 in three qubes, −0.01 in the fourth, slope about
   0.13 MiB used per MiB target). That is the sign a feedback loop would give; it does not prove one. If
   it is feedback, the real effect of the patch could be better or worse than the replay.
2. **Under the patch 16 of 17 balances are timer-run.** The patch turns 4.3 small rebalances a second into
   one large one every 5 s (1.7 GiB each, at an arbitrary phase of the oscillation). That is why N = 5 s
   moves more than N = 3 s (29.0 vs 25.9 GiB). It is rate limiting, not removal of the oscillation.
3. **Live lab.** The patched log has 328 balance decisions and 11 mem-set lines, no postponed balance and
   no timer run. The live run confirms the significance change and the avail-file write only; the report
   says so. The fidelity sentence "simulator reproduces the log within 1–5 %" is true for the unmodified
   code; nothing validates the simulator for the patched daemon.
4. **"0 qube-s memory below demand in every run"** is true for the runs in the report and false for the
   harder ones in claim 3.

Process remark for the parent session: the implementer stopped `qubes-qmemman` in the shared lab dom0 for
6 min 28 s (02:34:26–02:40:54) and ran the experimental daemon on every session's qubes. `BRIEF.md` says
not to restart dom0 services. dom0 is clean now, but any other session's measurement in that window ran
under the patched qmemmand.

## Claim 7 — security. CONFIRMED with two nuances

- No new parsing, key, watch, grant or privilege. The only qube-controlled input is still
  `memory/meminfo` through the unchanged digits-only parser. The timer runs dom0 code under the existing
  lock and uses `system_state`'s own xenstore handle, as the request handler already does.
- A qube cannot keep others' surplus postponed. The due time is fixed at the last applied balance plus 5 s,
  and every balance a qube can force is a full recompute for everyone. Timer threads are bounded by
  applied balances.
- A qube cannot gain by making itself "always urgent": reporting high use gets it up to its maxmem, as
  today. Pushing the system into the low-memory regime switches the rate limit off, which is today's
  behaviour.
- A qube that ignores its target costs one 0.5 s lock hold, is then marked `no_progress` and dropped from
  the donors, as today. The new follow-up timer adds at most one more such hold per 5 s; today the same
  qube can cause one per meminfo write.

Nuances:

1. The existing cross-qube signal (a qube's target follows other qubes' usage) is slowed for surplus
   changes but not for urgent ones: a sender that grows below its pref still moves everyone's target at
   once. "Coarser and rarer" is right; it is not removed.
2. One small new inference: a target change less than 5 s after the previous one now tells a qube that
   some qube was below its pref or memory was short. The size of other qubes' changes already leaks today,
   so this adds a label, not a channel. I do not consider it a weakening.

## Claim 8 — stacking with dom0-mgmt 0001–0003. CONFIRMED-WITH-CORRECTIONS

"Independent" is true for behaviour, not for the text. 0001 (skip unchanged `mem_set`) and this patch edit
adjacent lines at the end of `do_balance()`:

```
[fix-then-small] 0001-qmemman-do-not-re-send-unchanged-me: plain git apply FAILS, git am -3 OK
[small-then-fix] 0001-qmemman-do-not-re-balance-surplus-m: plain git apply FAILS, git am -3 OK
diff between orders (main): 0 lines; (r4.3): 0 lines        tests: 22 passed (all four stacks)
```

Both orders give the same tree on main and release4.3. 0002 and 0003 apply cleanly either way.
Recommended order: this patch first, then 0001 rebased on it, then 0002 and 0003. 0001 is not made
redundant: in the #11121 replay 59 of the 135 remaining mem-sets rewrite an unchanged target. 0003
(`poll_interval=None`) and the timer do not interact.

## Claim 9 — stuck balances. CONFIRMED, less bad than stated

At 1 GiB/s balloons the patch has more aborted balances (0 → 6 per 82 s). With slower balloons it has far
fewer than today, and no qube was marked `no_progress` in any run:

```
base  balloons  300 MiB/s: rebal 161 ... lock-busy  92% ... stuck 58      full: rebal 16 ... lock-busy 12% ... stuck 14
base  balloons  100 MiB/s: rebal 157 ... lock-busy 100% ... stuck 139     full: rebal 17 ... lock-busy 12% ... stuck 15
```

## Claim 10 — patch hygiene. CONFIRMED with remarks

- One commit, three files, `git format-patch` output equals the patch file, trailer present, cherry-pick
  to release4.3 clean, upstream main and release4.3 tips unchanged (`git ls-remote` today).
- Tests fail before and pass after on both branches. Five of the ten pre-fix failures are
  `AttributeError` (the new functions do not exist yet), so they show the API is new rather than a wrong
  behaviour; the other five are real behaviour failures.
- No test covers defect 4a, defect 4b's retry loop without a meminfo event, or the avail file after an
  applied balance.
- `black` / `pylint` / `mypy` clean: not re-checked.
- Non-urgent requests now evaluate urgency twice and `mem_info()` up to three times per decision. Cost is
  negligible; it is not the minimal form.

## What should change before this goes upstream

1. Restate the safety claim with the 1 GiB/s counter-example, or add a growth bypass and re-run the
   replays and stress cases (claim 3).
2. Fix 4a (assign the timer after `start()`) and 4b (clear the flag in `domain_list_changed()` or drop the
   retry), each with a test.
3. Call `refresh_mem_actual()` before the final avail-file write, with a test (claim 5).
4. Say in the report and the commit message that #11121 is undiagnosed upstream and that the replay is
   open-loop.
5. Rebase dom0-mgmt 0001 on top of this patch.

## Not verified

- No run of the patched daemon on real hardware, by anyone. The moving-target regime and the timer have
  never run live, also not in the lab.
- Real balloon speed and the real latency of the urgent path. Claim 3's sizes depend on them.
- Whether ballooning feeds back into reported usage on the #11121 machine.
- The direct Gemini review of this patch is a separate task; this file covers only the Fable review.
