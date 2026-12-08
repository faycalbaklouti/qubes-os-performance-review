# Adversarial verification, round 3, of `notes/qmemman-fix.md` — verifier `fable-r3` (anthropic/claude-fable-5-2)

2026-12-08. Scope: the round-3 delta only (tags `qmemman-fix-r3`, `qmemman-series-r3`, and the `-r4.3`
pair). My round-2 review is `notes/verify-qmemman-fix-fable-r2.md`. My scripts and outputs are in
`aws:/srv/qubes-lab/runs/perf-broad-20261208/verify-qmemman-fix-fable-r3/` (`adv/`, `sim/`, `results/`,
`clones/`).

## Short version

**Ship as a draft upstream PR: yes, after three wording corrections.** No code change is required.

All four round-2 points are closed and I could not reopen them. One qube alone can no longer switch the
rate limit off. I found no case where round 3 denies a growing qube something round 2 gave it.

Three statements in the report are wrong or too strong, and should be corrected before the PR text is
written from it:

1. **Two cooperating qubes still switch the rate limit off.** The report's bound "at most about
   (maxmem / 1.3) / 300 MiB balances per 5 s window" holds for one qube only. Round 2 behaves the same;
   I missed it then.
2. **"The balance count stayed at or below today's in every hostile run" has a counterexample** (same
   two-qube pattern, 50 reports per second: 387–397 applied balances per minute against 228–233 today).
   Honest qubes are still disturbed far less than today in that run.
3. **"Never shorter of memory than today in 9 of 10 cases" has a second exception**, in rounds 2 and 3
   alike: a qube with about 700 MiB of headroom that starts growing at 1 GiB/s (model: 0 → 2.5 s short by
   up to 240 MiB).

Everything here is on the real Python modules against a fake Xen (tier MODEL / UNIT / THREAD). **Nothing
was run live in this round**: the lab dom0 was unreachable at 05:16 (`socat ... dom0-ssh.sock: Connection
refused`). I did not restart or reset anything. No version of the patch has run on real hardware, so no
performance improvement may be claimed until the real-hardware A/B in §10 of the report is done.

## Verdict table

| # | Round-3 item | Verdict |
|---|---|---|
| 1 | Growth bypass: clamp at maxmem + "target already at maxmem" guard | **CONFIRMED-WITH-CORRECTIONS** — single-qube counter closed, no new denial of real growth; two-qube bypass and one starvation case need to be stated |
| 2 | `has_unknown_domains()` inside the `try`, retry | **CONFIRMED** — two low residuals |
| 3 | Series commit 2 never skips a domain's first `mem_set()` | **CONFIRMED** |
| 4 | Series commit 5, meminfo above 2^40 KiB rejected | **CONFIRMED-WITH-CORRECTIONS** — bound and test are right; "a few thousand digits" is unverified |
| 5 | Per-commit pre/post tests, `git am` on fresh clones, both branches | **CONFIRMED** |
| — | Overall | **Ship as draft PR after the wording fixes. Real-hardware A/B before any performance claim.** |

## What I ran

| what | result | tier |
|---|---|---|
| `git am` of `series-main/` and `series-release4.3/` on fresh shallow GitHub clones (tips `73933dd` / `16d5a73`, unchanged) | 5 of 5 apply; tree after every commit equals the tagged commit's tree (main `60f5238 eff8c9b 929ce0c 0c90a23 d424525`, r4.3 `a29b0d6 01a1219 7028a6b 842fad9 9659bfd`) | git |
| pytest per commit on those clones: parent + the commit's test file, then the commit (`results/percommit.txt`) | both branches: 25 failed → 37 passed; 1 failed → 39; 1 → 40; 1 → 41; 1 → 42. The single failing test is the commit's own each time | UNIT |
| mutations of the round-3 lines on the series trees, both branches (`results/mutation-and-c5.txt`) | each one is caught, see items 1–4 | UNIT |
| `black -l 80 --check`, `pylint --rcfile=.pylintrc` on the changed files, both clones | clean, 10.00/10 (black 26.12 from a venv, not the CI's pinned version; `mypy` not run) | lint |
| my round-2 counter harness `adv_g_counter.py`, 6 modes × 6 seeds × base / round 2 / round 3 / series | identical to the implementer's `results/round3/adv_g_counter.txt` (diff: 0 lines) | MODEL |
| new `adv_l_r3.py`, 8 modes × 6 seeds, and `adv_l_diag.py` (per-domain movement, 10 and 50 reports/s) | item 1 | MODEL |
| implementer's `starvation.py`, variants rebuilt by me from the tags | identical to `results/round3/starvation.txt` (diff: 0 of 40 lines) | MODEL |
| new `sim/growth_r3.py`: 10 growth cases aimed at the clamp and the guard, 6 seeds, base / r2 / r3 / series | item 1 | MODEL |
| `adv_h_unknown.py`, `adv_k_misc.py` (round 2) and new `adv_m_r3.py` (retry, restart, 400-digit meminfo) | items 2–4 | UNIT-style, real modules |
| real threads `adv_c_stress.py` on the series trees, 4 seeds × 2 branches, 15 s each | all exit 0, no traceback, no "Exception in thread" | THREAD |

## 1. Growth bypass clamp and guard. CONFIRMED-WITH-CORRECTIONS

Code: `qubes/qmemman/systemstate.py:507-520` in `postpone_balance()`, tag `qmemman-series-r3`:

```python
if dom.mem_used is None or dom.mem_max is None: continue
used = self.last_balance_used.get(domid)
if used is None: return False
if dom.last_target < dom.mem_max and (
    min(dom.mem_used, dom.mem_max) - min(used, dom.mem_max) > MAX_GROWTH_WITHOUT_BALANCE
): return False
```

**The round-2 attack is closed.** Applied balances per minute, mean of 6 seeds (`results/adv_g_counter.txt`,
`results/adv_l_r3.txt`):

```
                                              today   round 2   round 3 (fix = series)
no attacker                                   131.3     12.7      12.7
counter, qube already at its maxmem           131.2    123.0      12.7
counter + a second qube alternating           222.7    215.7      23.3   (= alternating alone, 23.3)
counter in a qube whose target is below maxmem 124.5   110.8      17.0   (`adv_l` machine, one more qube; no attacker there: 137.2 / 12.7 / 12.7)
invalid / valid toggle (first-report bypass)  220.2     32.0      32.0
```

Both new lines are tested: with the clamp removed `test_008` fails; with the guard removed `test_007` and
`test_009` fail. (`test_007` alone does not test the clamp; it still passes without it because the guard
covers that scenario. `test_008` does.)

**No real growth is newly denied.** Reasoning from the code:

- A balance can never raise a target above `mem_max`, so skipping a qube whose target already is `mem_max`
  loses nothing for that qube. Its growth only reshuffles surplus among the others.
- Growth above `mem_max` does not change `pref_mem()` (capped at `mem_max`, `algo.py:62-68`). If such a qube
  is below its preferred memory, the urgent path applies the balance, as today.
- `mem_max` is read again from xenstore in every `refresh_mem_actual()`, which `do_balance()` calls before
  `postpone_balance()`. A runtime `maxmem` change (qubesd rewrites `memory/hotplug-max`,
  `qubesvm.py:3232-3241`, and the daemon reads it at `systemstate.py:163-177`) is therefore seen by the guard at the next report.
- dom0 without `memory/static-max` gets `mem_max = all_phys_mem`, so its target is never "at maxmem" and
  its growth always counts. With `static-max` present (qubesd expects the key, `adminvm.py:50`; not checked
  live) it is treated like any qube: once its target is its static-max, its growth is ignored, and no
  balance could have given it more.
- After a qmemmand restart `last_target` is read back 16 MiB low (the xenstore offset), so the guard lets a
  qube at maxmem through until its first `mem_set()`. One balance at most; harmless.

Model check (`results/growth_r3.txt`, 6 seeds each, time some qube has less memory than it uses):

```
case                                                   today      round 2    round 3    rebalances r2 -> r3
16G 6q grower maxmem 4000 +3GiB/3s                      0.00       0.00       0.00       134 ->  97
16G 6q grower maxmem 4000 +3.6GiB/3s (over maxmem)    103.10     103.10     103.10       134 ->  95
16G 6q grower maxmem 4000 +3GiB/1.5s                    5.70       6.40       6.40       114 ->  95
8G 5q grower maxmem 2000 +1.5GiB/1.5s (over maxmem)   111.90     112.50     112.50       155 -> 152
32G 8q grower maxmem 4000 +3GiB/1.5s                    1.00       0.00       0.00       116 ->  89
16G 6q maxmem 1500->8000 at growth start, +3GiB/3s      0.00      15.20      15.20       132 -> 132
16G 6q maxmem 1500->8000 1 s into growth                19.50      19.70      19.40       132 -> 117
16G 6q dom0 (static-max 4096) +2GiB/2s                  0.00       0.00       0.00       115 ->  84
16G 6q dom0 (no static-max) +2GiB/2s                    0.00       0.00       0.00       117 -> 117
16G 10q dom0 (no static-max) +3GiB/2s                   0.80       0.00       0.00       418 -> 418
```

Round 3 equals round 2 in every case (largest difference 0.3 qube-seconds) with fewer rebalances. The
implementer's ten cases also reproduce exactly.

### Correction 1: two cooperating qubes still get every balance applied

The baseline a qube's growth is compared with is renewed at every applied balance. One qube alone cannot
use that: after its rise is applied it has to drop and wait for the next balance. Two qubes can: A rises
(applied; B is recorded low), A drops, B rises (applied; A is recorded low), and so on. Neither needs real
memory or a large maxmem; 301 MiB steps are enough. `adv_l_r3.py`, modes `osc1` (one qube) and `osc2` /
`osc2-small` (two qubes, 2000 MiB / 301 MiB steps), 10 reports per second, mean of 6 seeds:

```
                today    round 2   round 3
osc1            148.8     17.7      17.7
osc2            148.8     86.8      86.8
osc2-small      201.8    170.7     170.7     (340 reports, 170 applied: every rise goes through)
```

At 50 reports per second (`results/adv_l_diag.txt`, 3 seeds):

```
                          applied/min   honest qubes' targets moved   attackers' own targets moved
today      no attacker      117-147          23-28 GiB
today      osc2-small       228-233         124-128 GiB                 157-164 GiB
round 3    no attacker       12-13            7-10 GiB
round 3    osc2-small       387-397           9-11 GiB                  577-600 GiB
```

So in this run round 3 applies **more** balances than today's code. The reason is that each of its balances
is shorter (only the two attackers move), so more fit into a minute; in the harness the lock was held for
about 74 % of the minute against about 93 % today, and the honest qubes' targets moved about as little as
with no attacker. This is not a round-3 regression (round 2 gives the same numbers) and it does not make
anything worse for the other qubes than today. But these report sentences need changing:

- §6 and §4.5: "at most about (maxmem / 1.3) / 300 MiB extra balances per 5 s window, never more than
  today" is true for one qube. For two cooperating qubes the only limit is how fast qmemmand can balance.
- §6: "In every hostile run ... the balance count stayed at or below today's" is no longer true.
- Summary row "hostile qube ... 131 → 123 → 12.7" should say "one hostile qube".

The existing sentence "the rate limit is a performance measure, not a defence" already covers the security
side; keep it. A possible later refinement, not needed for a draft: let the growth bypass fire only when the
growing qube's headroom (`last_target` minus its new preferred memory) is actually small. It would need the
starvation cases re-run.

### Correction 2: one more case where the patch is slower than today

"maxmem raised 1500 → 8000 at the moment growth starts": today 0, rounds 2 and 3 2.5 s per run short by up
to 240 MiB. The qube sits at its old maxmem with 700 MiB of headroom and grows at 1 GiB/s. Today's code
rebalances at the first report; the patch waits for 300 MiB of growth, and in the model the balloon
(1000 MiB/s) then never catches up with the growth (1024 MiB/s) until the ramp ends. The realistic variant
(the user raises maxmem because the qube is already short) is equal to today (19.4 against 19.5). The
trigger is narrow, but §4.3 and §6 should say "9 of 10 of the implementer's cases" and name this as a
second known exception. Same in round 2, so not a round-3 regression.

Small note: my single-qube `stair` mode went 41.7 → 49.0 from round 2 to round 3 (today 234.7), while the
report's `sawtooth` went 56.2 → 31.7. Round 3 is not better than round 2 in every trace; both stay far
below today.

## 2. `has_unknown_domains()` inside the `try`. CONFIRMED

`qubes/tools/qmemmand.py:72-101` at the tag: the due time is moved on by 5 s first, then the check and `do_balance()`
run inside one `try`.

```
[r2final] H6 deferred_balance() raised OSError('hypercall failed') out of the timer thread; ... applied 0
[r3final] H6 timer survived ... 60 s quiet after the error went away: applied 1 | timer runs 3 | flag False
[r3final] M1 120 s of failing has_unknown_domains(): calls 24, gaps [5.0] s, timers pending 1, applied 0, lock free True
[r3final] M1 ... 10 s after it works again: applied 1, timers pending 0, flag False, deferred None
```

H6 is the same on `r3final43`; M1 is the same on `r3series` and `r3series43`. Residuals, both low:

- The retry has no cap and logs one traceback every 5 s for as long as the call fails. In that state every
  meminfo event fails and logs as well, so this adds little.
- A failure inside `do_balance()` in the timer is **not** retried (M2: 1 timer run in 60 s, nothing
  pending): `deferred_balance_time` is cleared before the call. The postponed balance then waits for the
  next meminfo or domain event, as in round 2. The changelog wording ("a failure is logged and retried")
  is correct only for `has_unknown_domains()`.

The round-3 test file on the round-2 fix commit fails exactly the four new tests (`TC_20 test_007-009`,
`TC_30 test_005`; `results/r2-code-r3-tests.txt`). With the "try later" assignment removed, the test run
did not finish within its 300 s timeout instead of failing cleanly (cause not investigated).

## 3. Commit 2 never skips the first `mem_set()`. CONFIRMED

`memset_called` lives in `DomainState`, starts `False`, and is set in `mem_set()` (`systemstate.py:213`;
the skip is at `:660`), which every caller goes
through (`do_balance`, `do_balloon`, `do_balloon_dom`, `inhibit_balloon_up`). A restarted qmemmand builds
new `DomainState` objects, so every domain's first target is sent again.

```
[base]     K1 domain_setmaxmem calls for the new qube 7: 1      [r3series] K1 ... 1      (round 2: 0)
[r3series] M3 restart: targets read back 16 MiB low; setmaxmem after the initial meminfo events for ['0','1','2','3','4']
```

Qubes 3 and 4 in M3 sit at their maxmem and are still sent. Without `and dom.memset_called`, `test_021`
fails. Same on release4.3.

Theoretical residual: the flag is set before the two hypercalls, whose exceptions upstream already
swallows. If `domain_setmaxmem` failed for a living domain, upstream would try again at every balance and
the series only when the target changes. I know of no way for that call to fail on a living domain; I did
not check the Xen source in this round.

## 4. Commit 5, meminfo above 2^40 KiB. CONFIRMED-WITH-CORRECTIONS

- **Bound:** `> 2**40` KiB is rejected, `2**40` KiB (2^50 bytes, 1 PiB) is accepted. The test checks both
  sides; changing `>` to `>=` makes it fail. Every value up to the bound is parsed exactly as before
  (`int(x) * 1024`), so nothing changes for a real qube.
- **The error is real on upstream:** the commit's test on fresh clones of both branches fails with
  `algo.py:56: OverflowError: int too large to convert to float` (`results/c5-fresh-upstream.txt`). Values
  of 306 digits or more overflow.
- **Effect on the real modules** (`adv_m_r3.py` K3, fake Xen): after one qube's 400-digit meminfo, a memory
  request that needs 1 GiB from the other qubes gets **no answer** on upstream (the handler logs the
  exception) and `OK` with commit 5. `do_balance()` raises on upstream and works with commit 5.
- **A rejected value** sets `mem_used = None`: the qube is left out of balancing and keeps its target. Any
  malformed value does that today, so this gives a qube nothing new.

Corrections:

- The commit message says "a qube can write a few thousand digits to its memory/meminfo key". Nobody
  verified what xenstored accepts. I could not check it either (dom0 unreachable, and writing such a value
  on the shared lab would break balancing for other sessions). 306 digits are enough for the error, so the
  message should say "a few hundred digits" and keep its last sentence ("reproduced in a unit test only,
  not demonstrated on a live system"). **No security impact demonstrated**; if it works live it is a
  denial of service of memory balancing and of VM starts that need ballooning, by any qube with a
  meminfo key.
- `int()` itself raises `ValueError` above 4300 digits (Python 3.12 here; dom0's version not checked).
  That path is unchanged by the commit, is caught by the watcher's `except`, and I expect xenstore's
  message size to make it unreachable. Not verified.

## 5. Series mechanics. CONFIRMED

See "What I ran". Both series apply to today's upstream tips with `git am`, give exactly the tagged trees,
and each commit's own test fails on its parent and passes on the commit, on main and release4.3. The four
patches in `round3-fixups/` were not applied one by one; I checked the squashed results instead. The
commits are unsigned (`%G?` = N); the submitter has to sign them.

## Before the draft PR

1. Report §4.5 / §6 / summary: say "one qube"; add the two-qube result; drop "balance count at or below
   today's in every hostile run".
2. Report §4.3 / §6: add the "headroom about 700 MiB, growth 1 GiB/s" case as a second exception.
3. Commit 5 message: "a few hundred digits", or verify the size live on a throwaway lab first.
4. Sign the commits.
5. Present the PR as a draft with model and unit evidence only. Performance numbers only after the
   real-hardware A/B plan.

## Not verified

- Anything live. Lab dom0 unreachable; package freshness of the lab not checked in this round.
- Real hardware: never run.
- `mypy`; the CI's pinned `black` version.
- What size of `memory/meminfo` xenstored really accepts; dom0's Python version and digit limit.
- Whether `domain_setmaxmem` can fail for a living domain (Xen source not read this round).
- The lock-held percentages in correction 1 are computed from the harness clock (time not spent in report
  ticks), not measured on a real daemon.
