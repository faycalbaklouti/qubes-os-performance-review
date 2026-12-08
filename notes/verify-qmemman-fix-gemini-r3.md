# Adversarial Verification of `notes/qmemman-fix.md` (Round 3 Delta) — Verifier `gemini-r3` (`gemini-4-carbon`)

Date: 2026-12-08
Scope: Round-3 delta only (prior reviews: `notes/verify-qmemman-fix-gemini-r2.md`, `notes/verify-qmemman-fix-fable-r2.md`)
Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/qmemman-fix.md` (Round 3)
Reviewed tags & patches (`qmemman-fix/qubes-core-admin`, `qmemman-fix/round3-fixups/`, `qmemman-fix/series-{main,release4.3}/`, `patches/qubes-core-admin/qmemman-churn/`):
- Standalone fix: `755bee58184c` (`qmemman-fix-r3` on `main` `73933dd1f5c4`) / `1b1112e9` (`qmemman-fix-r3-r4.3` on `release4.3` `16d5a7333423`); verified tree-identical to `perf/qmemman-churn-dev` autosquashed (`0001..0002` in `round3-fixups/`) and `0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch`.
- 5-commit series (`qmemman-series-r3` on `main`: `755bee58`, `45e2f0df`, `6600ee81`, `b96b1a37`, `94b40402`; `qmemman-series-r3-r4.3` on `release4.3`: `1b1112e9`, `ac2232f2`, `88dcc04c`, `a1a60ca4`, `5a7098bc`); verified tree-identical to `perf/qmemman-series-dev` autosquashed (`0003..0004` `amend!` fixups).

All clones, `git am` checks, per-commit tests, linters, and adversarial probes ran in `/dev/shm` tmpfs on AWS and were removed immediately (`0` bytes left on disk).

---

## Final Verdict: **SHIP FOR DRAFT UPSTREAM PR**

Every round-2 defect and polish item raised by Fable (`fable-r2` items 1, 3, 4, side observation 6) and Gemini (`gemini-r2` item 3 prose + `last_target < mem_max` guard) is cleanly closed, covered by failing-before / passing-after unit tests, and introduces no regressions or security-model changes. Before opening the draft PR, the submitter only needs to:
1. GPG-sign the commits (`git rebase --exec 'git commit --amend --no-edit -S' ...`), and
2. Frame the PR as a **draft awaiting the §10 real-hardware A/B validation** (keeping Commit 5 clearly labeled—or split into its own small PR if maintainers prefer—as an independent robustness fix for existing `algo.py` code).

---

## Round-3 Delta Verdict Table

| # | Round-3 Check | Verdict | Key Evidence (`file:line` & Probe Output) |
|---|---|---|---|
| 1 | Growth-bypass clamp at `maxmem` + `dom.last_target < dom.mem_max` guard (`systemstate.py:506-520`) — remaining abuse paths or legitimate-growth denials (runtime `maxmem` change, `hotplug-max`, `dom0`) | **CONFIRMED** | Closes Fable's unbounded-counter bypass (`adv_g_counter.py` seed 1: `r2 126 → r3 13` balances/60 s, matching `none: 13`) and Gemini's target-at-`maxmem` surplus-reshuffle (`adv_capped_steps.py`: `r2 9 → r3 1` immediate + `1` timer). No legitimate-growth denial across runtime `hotplug-max` up/down, non-hotplug `static-max`, or capped/dynamic `dom0`. |
| 2 | `has_unknown_domains()` inside `try` in `deferred_balance()` (`qmemmand.py:78-95`) | **CONFIRMED** | Advancing `deferred_balance_time = now + 5s` before `try` and clearing it only before `do_balance()` ensures transient `has_unknown_domains()` hypercall errors release `GLOBAL_LOCK`, log once, and retry in 5 s (`P2-unknown-doms-transient-err: flag=False writes=2 pending_timers=0`), while a `do_balance()` exception clears `deferred_balance_time` so the timer does not spin (`P2-do_balance-err-no-spin: deferred_time=None pending_timers=0`). |
| 3 | Commit 2 (`45e2f0df` / `ac2232f2`) never skipping a domain's first `mem_set()` (`domainstate.py:39`, `systemstate.py:213, 660`) — incl. `qmemmand` restart & paused disposables | **CONFIRMED** | `dom.memset_called` starts `False` on `add_domain()` (new VM and `qmemmand` restart) and stays `False` while `dom.paused` skips `mem_set()`. Verified on new `memory == maxmem` VMs (`TC_20 test_021`), paused→unpaused preloaded disposables (`P3-unpaused-dispvm-first-memset: calls=1`), and `qmemmand` restart (`P3-qmemmand-restart: [0, 1, 2, 4, 5]` on 1st balance, `[1, 2]` on 2nd). |
| 4 | Commit 5 (`94b40402` / `5a7098bc`) rejecting `meminfo > 2^40` KiB (`algo.py:38, 48-52`) — bound correctness, legitimate values, `OverflowError` on upstream | **CONFIRMED** | `MAX_MEMINFO_KB = 2**40` (`1 PiB`, far above Xen's physical RAM limit and 300 orders of magnitude below `float` max `1.8e308`) leaves all `0..2^40` KiB values (incl. 4063-byte leading-zero XenStore payloads, below CPython's 4300-digit `int()` cap) unchanged. `TC_00 test_001` reproduces `OverflowError: int too large to convert to float` at `algo.py:56` on unmodified `main` & `release4.3` and passes standalone or in series. |
| 5 | Per-commit pre/post tests on both branches & `git am` on fresh GitHub clones | **CONFIRMED** | Fresh `github.com/QubesOS/qubes-core-admin` clones (`main` `73933dd1`, `release4.3` `16d5a733`, verified current via `git ls-remote`): clean `git am` of standalone `0001` and 5-patch series, trees `100%` identical to tags. Per-commit `PRE → POST` on both branches: `25F→37P`, `1F→39P`, `1F→40P`, `1F→41P`, `1F→42P`. `black -l 80` clean (`5 files`), `pylint` `10.00/10`, `timer_realthread.py` `PASS`. |

---

## Concise Item-by-Item Notes

### 1. Growth-Bypass Clamp & `last_target < mem_max` Guard (`systemstate.py:506-520`)
- **Remaining abuse paths:** None that defeat the rate limit beyond indistinguishable sub-`maxmem` growth.
  - Because `min(dom.mem_used, dom.mem_max) - min(used, dom.mem_max)` caps both current and baseline usage at `dom.mem_max`, writing arbitrarily rising values above `maxmem` yields `0` growth even on a tight host where `dom.last_target < dom.mem_max`.
  - Because `dom.last_target < dom.mem_max` disables the bypass once a domain holds `100%` of its `maxmem`, a target-capped qube stepping `mem_used` from `305 → 3050 MiB` can no longer force immediate Pass-2 (`algo.py:160`) surplus reshuffles between other qubes (`9 → 1` immediate balance).
  - Because `last_balance_used` is updated only on *applied* balances (`systemstate.py:605-609`), sawtooth drops inside a 5 s window do not reset `last_balance_used` unless an applied balance occurs while the qube reports low usage (`sawtooth` drops from `56.2/min` in r2 to `31.7/min` in r3 vs `242.8/min` stock).
  - Report §6 prose accurately states what the rate limit guarantees and no longer makes the false "capped qube" claim.
- **No legitimate-growth denial:**
  - *Honest VMs in steady state:* guest `MemTotal < maxmem`, so `min(used, mem_max) == used` always, and `last_target < mem_max` is `False` only when `algo.balance()` already cannot grant the qube another byte.
  - *Runtime `maxmem` change (`qubesvm.py:3229-3241` writes `memory/hotplug-max`):* `do_balance()` runs `refresh_mem_actual()` (`systemstate.py:591`, reading `hotplug-max` at `:163-175`) *before* `is_balance_req_urgent()` and `postpone_balance()`. Tested both when a capped VM (`1200 MiB`) already had high `mem_used = 1100 MiB` (`urgent` fires immediately on `maxmem → 4000 MiB`: `1200 → 2893 MiB`) and when it had low `mem_used = 500 MiB` and then grew `+350 MiB` below `old_target` (`postpone_balance()` growth bypass fires immediately: `1200 → 2444 MiB`). Lowering `maxmem` (`4000 → 1500 MiB`) shrinks target to `1500 MiB` at the end of the 5 s window (or immediately outside it).
  - *Non-hotplug qubes (`hotplug-max` absent, `static-max` present):* `use_hotplug` is `False`, so `mem_set()` does not overwrite `static-max` (`:231`), preserving `dom.mem_max`.
  - *`dom0`:* with default `dom0_mem=max:4096M` (`last_target == mem_max == 4096 MiB`), `dom0` cannot grow anyway; with dynamic `dom0` (or missing `static-max` → `dom.mem_max = self.all_phys_mem`, `#307`), `dom.mem_max` is a positive `int`, `last_target < mem_max` holds, and `+350 MiB` growth immediately bypasses postponement (`4850 → 5719 MiB`). `if dom.mem_used is None or dom.mem_max is None: continue` also guards against a domain vanishing from `xc.domain_getinfo()` before `refresh_mem_actual()` populates `mem_max`.

### 2. `has_unknown_domains()` Inside `try` (`qmemmand.py:78-95`)
- Verified all four execution branches of `deferred_balance()`:
  1. `has_unknown_domains()` raises → `deferred_balance_time` is already `now + 5s`, `force_refresh_domain_list` stays `True`, exception logged, `GLOBAL_LOCK` released, `schedule_deferred_balance()` arms a 5 s retry timer that applies the balance once the hypercall succeeds even with zero subsequent XenStore events (`TC_30 test_005`, `timer_realthread.py` case 5, `P2`).
  2. `has_unknown_domains()` returns `True` → waits 5 s (unchanged from r2; residual Fable 1a remains documented in §7 5b as non-occurring in normal Qubes 4.3 steady state).
  3. `has_unknown_domains()` returns `False` (or flag `False`) → clears flag and `deferred_balance_time = None`, calls `do_balance()`; if `do_balance()` hits a stuck donor (`systemstate.py:651`), `do_balance()` sets a new `deferred_balance_time` and `schedule_deferred_balance()` arms the follow-up timer.
  4. `do_balance()` raises → `deferred_balance_time` was cleared to `None` at `:90`, so `schedule_deferred_balance()` does *not* enter an endless 5 s error-retry loop; recovery awaits the next XenStore event as upstream does.

### 3. Commit 2 First `mem_set()` Guarantee (`domainstate.py:39`, `systemstate.py:213, 660`)
- Verified across all domain lifecycles:
  - **New domain with `memory == maxmem`:** `DomainState.memset_called` starts `False`, so the first `do_balance()` calls `mem_set()` and sets Xen's `domain_setmaxmem(target_kb + 1024)` (`TC_20 test_021` fails on r2 commit 2 `cf89d5a7`, passes on r3 commit 2 `45e2f0df`).
  - **Paused preloaded disposables:** while `dom.paused` is `True`, `if dom.paused: continue` (`:658`) runs *before* `mem_set()`, keeping `dom.memset_called == False` until the domain is unpaused and actually receives its first `mem_set()` (`P3-unpaused-dispvm-first-memset`).
  - **`qmemmand` restart:** fresh `SystemState` constructs every running domain with `memset_called = False` (and previously balanced domains also have `target = last_val - 16 MiB` in XenStore), so the first applied balance after restart calls `mem_set()` + `domain_setmaxmem()` once for every active balanced domain (`[0, 1, 2, 4, 5]`), then skips unchanged targets thereafter (`[1, 2]`).
  - **Prior `do_balloon()` / `do_balloon_dom()` / `inhibit_balloon_up()`:** all invoke `self.mem_set()`, which sets `domain_setmaxmem` and `last_target = val`, so `memset_called = True` accurately reflects that `qmemman` has already enforced the Xen limit for `val`.

### 4. Commit 5 Rejecting `meminfo > 2^40` KiB (`algo.py:38, 48-52`)
- **Bound & type safety:** `xen.lowlevel.xs.read()` returns `bytes`, so `.isdigit()` accepts only ASCII `'0'..'9'`. XenStore's wire limit (`XENSTORE_PAYLOAD_MAX = 4096` bytes, max value `~4063` bytes) is strictly below CPython 3.11–3.13's `sys.get_int_max_str_digits()` (`4300`), so `int(untrusted_meminfo)` cannot raise `ValueError` even on `4063` digits (tested with `4050` leading `'0'`s + `2**40` and `4063` `'9'`s). At `MAX_MEMINFO_KB = 2**40` (`1 PiB` = `2**50` bytes), `dom.mem_used * 1.3 = 1.4636698788954112e+15` cannot overflow IEEE-754 `float` (`~1.8e308`) and is immediately clamped to `dom.mem_max` in both `pref_mem()` and `postpone_balance()`.
- **Legitimate values & upstream reproduction:** Every legitimate guest/dom0 `MemTotal` (`<< 1 PiB`) behaves identically to upstream. On unmodified upstream `main` (`73933dd1`) and `release4.3` (`16d5a733`), `TC_00 test_001_meminfo_too_large` fails with `OverflowError: int too large to convert to float` (`qubes/qmemman/algo.py:56`), and passes when Commit 5 is applied either standalone or as commit 5/5.

### 5. Fresh `git am` & Per-Commit Pre/Post Verification
```text
Fresh GitHub main:       73933dd1f5c4ae1669eae84835cf20afbd75ed29  (c1 & tip tree match: YES; solo 0001: YES)
Fresh GitHub release4.3: 16d5a7333423497c0dcfd4ced50a69e958b0743b  (c1 & tip tree match: YES; solo 0001: YES)
churn-dev / series-dev autosquash == qmemman-fix-r3 / qmemman-series-r3: YES / YES
Exported patches/qubes-core-admin/qmemman-churn/ == qmemman-fix/series-*: YES

main & release4.3 per-commit pytest (identical counts on both branches):
  commit 1: PRE=[25 failed, 12 passed] -> POST=[37 passed]   (on r2 c1: 4 failed, 33 passed — the 4 new r3 tests)
  commit 2: PRE=[ 1 failed, 38 passed] -> POST=[39 passed]   (test_021 also fails on r2 c2 cf89d5a7)
  commit 3: PRE=[ 1 failed, 39 passed] -> POST=[40 passed]
  commit 4: PRE=[ 1 failed, 40 passed] -> POST=[41 passed]
  commit 5: PRE=[ 1 failed, 41 passed] -> POST=[42 passed]   (standalone on upstream: OverflowError -> 8 passed)
black --check -l 80 (5 files): unchanged | pylint (.pylintrc, 5 files): 10.00/10 | timer_realthread.py: PASS
```
