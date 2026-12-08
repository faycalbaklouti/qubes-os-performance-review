# Adversarial Verification of `notes/qmemman-fix.md` (Round 2) — Verifier `gemini-r2` (`gemini-4-carbon`)

Date: 2026-12-08
Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/qmemman-fix.md` (Round 2)
Prior round-1 reviews checked: `notes/verify-qmemman-fix-gemini.md`, `notes/verify-qmemman-fix-fable.md`
Reviewed commits & patch series (`qmemman-fix/qubes-core-admin` & `patches/qubes-core-admin/qmemman-churn/`):
- Standalone fix: `485de59772ca` (`perf/qmemman-churn` on `main` `73933dd1f5c4`) / `a80f6abb35ec` (`perf/qmemman-churn-r4.3` on `release4.3` `16d5a7333423`, v4.3.53); verified byte-identical to `perf/qmemman-churn-dev` (`be9ed466` + 5 fixups) and `0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch`.
- 4-commit series on `main` (`perf/qmemman-series`): `485de597`, `cf89d5a7`, `f886baf9`, `b1808ca3` (`series-main/0001..0004`).
- 4-commit series on `release4.3` (`perf/qmemman-series-r4.3`): `a80f6abb`, `ed250000`, `56e62f80`, `48c2a383` (`series-release4.3/0001..0004`).

All verification clones, unit tests, linters, and adversarial PoCs were executed in `/dev/shm` tmpfs on AWS and removed immediately (`0` bytes added to AWS disk; `dom0` accessed strictly read-only).

---

## Overall Recommendation: **SHIP** (with 1 minor report correction & 2 optional defense-in-depth notes)

All **five** round-1 code defects and functional regressions identified across the Gemini and Fable round-1 reviews (Gemini Bug A / Fable 4b infinite timer & stranded RAM; Gemini Bug B / Fable 4a `Timer.start()` permanent failure; Fable Claim 3 `1 GiB/s` growth starvation; Gemini Item 3 boot-expansion delay; Fable Claim 5 & Gemini Item 4 `qmemman-avail-mem` post-balance `-1.08…-1.55 GiB` error, abort-path omission, and redundant rewrites) are **genuinely closed** in `485de597` / `a80f6abb` and covered by deterministic pre-fail / post-pass unit tests. All four series commits apply cleanly via `git am` on fresh `main` and `release4.3`, pass `pytest` (`36 passed`), `timer_realthread.py` (`PASS`), `black --check -l 80`, and `pylint --rcfile=.pylintrc` (`10.00/10`).

**Remaining conditions (non-blocking for upstream PR, listed in detail below):**
1. **Report prose correction (§6, "capped qube"):** Restate *"a capped qube's reports do not change any target, so its requests stay insignificant"* to say *"once a qube's `pref_mem` reaches `maxmem` (`mem_used >= maxmem / 1.3`)"* — while `last_target == mem_max` with `pref_mem < mem_max`, `algo.py:156`'s equal `mem_left` bonus shifts memory between asymmetric uncapped qubes, allowing up to `floor((maxmem / 1.3) / 300 MiB) = 10` growth-bypass balances per 5 s window (`~2.2 Hz` max vs unbounded `10–100+ Hz` today). Optionally guard the growth bypass in `postpone_balance()` with `dom.last_target < dom.mem_max` (`systemstate.py:495`) to reduce that cap from `~10` to `0` once a qube already holds `maxmem`.
2. **Optional defense-in-depth in `has_unknown_domains()` (`systemstate.py:101-107`):** Standard Qubes OS 4.3 creates `/local/domain/<domid>/domid` for every Xen domain including HVM stubdomains (`*-dm`), so `has_unknown_domains()` never wedges; checking `self.xs.read("", f"/local/domain/{domid}/domid") is not None` inside `has_unknown_domains()` would also prevent a 5 s retry loop in the hypothetical non-standard case where a raw `xc_domain_create` domain exists without XenStore `/local/domain/<id>/domid` and a later VM start fails after `do_balloon`.
3. **Upstream PR framing:** Keep the `"Related to QubesOS/qubes-issues#11121"` wording and explicitly note that `#11121` numbers are open-loop log replays + discrete-event models awaiting real-hardware validation on affected desktops.

---

## Verdict Table (Per Round-2 Item)

| # | Round-2 Item / Focus Area | Verdict | Key Evidence & Notes |
|---|---|---|---|
| 1 | Bug A / Fable 4b fix (`force_refresh_domain_list` lifecycle + `has_unknown_domains()`) & remaining stranded-RAM / endless-timer paths (`set_mem`, failed VM start, `maxmem=0` PCI qubes, `dom0`, stubdomains) | **CONFIRMED** | Round-1 Bug A reproducer (`set_mem({2:0})` + `@releaseDomain` inside 5 s): `v1` strands `5,936 MiB` and spawns `7+` timers (`0.2 Hz` forever) → `r2` spawns `1` timer, distributes all freed RAM (`xen_free = 288 MiB`, `dom 1 = 12,000 MiB`, `active_timers = 0`). Live `dom0` check confirms `sys-usb`/`sys-net` (`maxmem=0`), `dom0`, and HVM stubdomains (`sys-usb-dm`, `sys-net-dm`) all have `/local/domain/<id>/domid` and enter `dom_dict`, so `has_unknown_domains()` never wedges on Qubes 4.3. (See §1 for failed-start without prior postponed balance and non-standard-Xen `EdgeD` note.) |
| 2 | Bug B / Fable 4a fix (`deferred_balance_timer` assigned after `timer.start()` + `try/except` in `deferred_balance()`) | **CONFIRMED** | Re-tested in `XSWatcher.meminfo_changed()` (`qmemmand.py:57-70, 93-98`): after transient `RuntimeError("can not start new thread")`, `deferred_balance_timer` stays `None` (`v1`: non-`None`), `GLOBAL_LOCK` is released, and the next event re-arms the timer and applies the balance (`writes = 3` vs `v1: 0`). |
| 3 | `300 MiB` growth bypass (`MAX_GROWTH_WITHOUT_BALANCE`, Fable Claim 3) & malicious-qube abuse audit | **CONFIRMED-WITH-CORRECTIONS** | Closes `1 GiB/s` growth shortfall (`2.4 → 0.0` and `6.9 → 0.0` qube-s below demand) with `#11121` unchanged (`17` balances, `29.0 GiB`). **Abuse bound:** strictly `≤` stock `qmemman` (`≤ ~11` balances / `5 s` ≈ `2.2 Hz` for `maxmem=4000 MiB` regardless of XenStore write rate, vs unbounded `10–100+ Hz` today). **Correction to §6 prose:** a qube with `last_target == mem_max` (`4000 MiB`) but `pref_mem < mem_max` (`mem_used` in `305..3076 MiB`) *does* still shift other uncapped qubes' targets (`8` forced balances in `<1 s`, moving `~2.8 GiB`) via `algo.py:156` equal `mem_left` splitting; target movement stops only at `pref_mem == mem_max` (`mem_used >= 3077 MiB`). |
| 4 | First-`meminfo` bypass (`used is None` in `postpone_balance()`, Gemini Item 3) & malicious-qube abuse audit | **CONFIRMED** | New `400 MiB` qubes booting inside a 5 s window expand immediately on their first valid `meminfo` (`TC_20 test_006`, `stress.py` `new qube in interval`: `v1 +0.72 s` [up to `5 s`] → `final -0.07 s`). Because `last_balance_used` is rebuilt only on *applied* balances (`systemstate.py:591-595`), alternating invalid `b"x"` and valid `b"2000000"` at `10 Hz` yields only `8` balances in `20 s` (`0.4 Hz`, max `2` per `5 s` window) vs `200` on stock upstream (`−96%`). |
| 5 | `qmemman-avail-mem` fixes (`refresh_mem_actual()` post-balance, abort-path write, unchanged skip, `OSError` log — Fable Claim 5, Gemini Item 4) | **CONFIRMED** | `refresh_mem_actual()` before `update_avail_mem_file(get_free_xen_mem())` (`systemstate.py:640-641, 649-650`) eliminates double-subtraction of newly raised targets (`0 MiB` error post-balance vs `-1082…-1550 MiB` in `v1`/stock; `#11121` max error `695 → 5 MiB`). Abort path now updates file; unchanged writes are skipped (`TC_20 test_014`); `OSError` cannot abort `schedule_deferred_balance()`. |
| 6 | Commit 4 `serve_requests()` (`while True: server.handle_request()`) | **CONFIRMED** | Audited against Python 3.12/3.13 `socketserver.BaseServer`: `handle_request()` blocks in `selector.select(None)` (`0` idle wakeups vs `2/s` in `serve_forever(0.5)`), retries cleanly on `EINTR`, catches `OSError` on `accept()`, and handles request exceptions identically to `serve_forever()`. Verified by `TC_50 test_000` (`≤ 1` context switch in `1.5 s`). |
| 7 | 4-commit series correctness (`series-main/`, `series-release4.3/`), per-commit tests, linters & report honesty | **CONFIRMED** | Clean `git am` on fresh `main` (`73933dd1` → tree identical to `b1808ca3`) and `release4.3` (`16d5a733` → tree identical to `48c2a383`). Every commit fails its new test(s) on its parent (`21`, `1`, `1`, `1` failures) and passes all tests on the commit (`33`, `34`, `35`, `36` passed) on both branches; `v1` fails all `11` round-2 tests. `black -l 80` clean; `pylint` `10.00/10`; all round-1 caveats (`#11121` open-loop, `lock_wait_max_ms` `602 → 799 ms` / `1099 ms`, `8G 5q` `1.1 → 1.7 qube-s`, side-channel nuances) accurately documented. |

---

## Detailed Verification & Adversarial Findings

### 1. Re-running Round-1 Bug A/B Reproducers & Auditing Remaining Stranded-Memory / Endless-Timer Paths

We drove the real `XSWatcher`, `QMemmanReqHandler`, `schedule_deferred_balance()`, `deferred_balance()`, and `SystemState` across `BASE` (`73933dd1`), `V1` (`be9ed466`), `R2` (`485de597`), and `R2-SERIES` (`b1808ca3`):

```text
[BASE]        BugA (set_mem+kill): flag_after_setmem=True  timers_created=0 active_timers=0 xen_free_MiB=288  dom1_MiB=12000
[V1]          BugA (set_mem+kill): flag_after_setmem=True  timers_created=7 active_timers=1 xen_free_MiB=5936 dom1_MiB=6351
[R2-485de597] BugA (set_mem+kill): flag_after_setmem=False timers_created=1 active_timers=0 xen_free_MiB=288  dom1_MiB=12000
[R2-SERIES]   BugA (set_mem+kill): flag_after_setmem=False timers_created=1 active_timers=0 xen_free_MiB=288  dom1_MiB=12000

[V1]          BugB (Timer.start fail): timer_global_after_fail_is_None=False timer_recovered_and_balanced=False writes=0
[R2-485de597] BugB (Timer.start fail): timer_global_after_fail_is_None=True  timer_recovered_and_balanced=True  writes=3
```

Audit of every remaining domain/lifecycle path requested:

1. **Failed VM start after `do_balloon(memory)` returns `True` (`qubes/vm/qubesvm.py:1573-1643`):**
   - *When a balance was already postponed (`deferred_balance_time is not None`):* `QMemmanReqHandler.handle()` sets `got_memory = True` → `force_refresh_domain_list = True` on disconnect (`qmemmand.py:254-256, 277`). When the timer fires (`qmemmand.py:77-85`), `system_state.has_unknown_domains()` checks `xc.domain_getinfo()`, finds no unknown non-dying domain, clears `force_refresh_domain_list = False`, runs `do_balance()`, returns the ballooned RAM to existing qubes, and stops (`0` active timers).
   - *When NO balance was postponed (`deferred_balance_time is None`) and the desktop is completely silent (`0` subsequent `meminfo` events):* `QMemmanReqHandler.handle()` does not call `do_balance()` or arm a timer (`timers_created=0`, so **no endless timer**), leaving the `do_balloon()`-freed RAM in Xen free memory (`EdgeE: timers_created=0 xen_free_MiB=1600`) until the next `meminfo` or `@introduceDomain`/`@releaseDomain` event — **identical to `BASE` (`73933dd1`) today**, and immediately usable by the next VM start. (The same holds after `set_mem({xid: 0})` + normal preloaded-disposable `pause`, which fires no `@releaseDomain`.)
2. **Qubes that never write `meminfo` (PCI HVM qubes with `maxmem=0`, e.g. `sys-net`, `sys-usb`):**
   - Read-only check on live Qubes 4.3.2 `dom0` confirms `sys-usb` (`dom=1`) and `sys-net` (`dom=3`) have `/local/domain/{1,3}/domid` and `has_meminfo=no`.
   - `@introduceDomain` calls `XSWatcher.domain_list_changed()`, adding them to `system_state.dom_dict` with `dom.mem_used = None` and clearing `force_refresh_domain_list = False` (`qmemmand.py:180-181`).
   - In `postpone_balance()` (`systemstate.py:487-489`), `if dom.mem_used is None: continue` skips them, so they never falsely trigger the `used is None` first-report bypass. Starting and stopping a `maxmem=0` PCI HVM + stubdomain inside a 5 s window with zero `meminfo` events (`EdgeC`) properly waits if the timer fires before `@introduceDomain` (`waited_before_intro=True`), clears the flag on `@introduceDomain` (`flag_after_intro=False`), and after shutdown redistributes the freed `544 MiB` via a single 5 s timer (`active_timers=0, xen_free_MiB=74`).
3. **`dom0` (`Domain-0`):**
   - Live `dom0` has `/local/domain/0/domid = "0"`, `target = 4177920`, `static-max = 4194304`, `hotplug-max = None`, `meminfo = 1555412`. `dom0` is added to `dom_dict` at `qmemmand` startup, keeps `DOM0_MEM_BOOST = 350 MiB` in `algo.pref_mem()`, benefits from both `is_balance_req_urgent()` and the `300 MiB` growth bypass whenever `dom0` is below `mem_max`, and in Commit 3 (`f886baf9`) still reads `static-max` (or falls back to `all_phys_mem` when `static-max` is absent, `#307`) because `hotplug-max` is `None`.
4. **Stubdomains ("which Xen runs but qmemman does not track"):**
   - **Live `dom0` & `#11121` verification:** While `algo.balance()` ignores stubdomains (`mem_used` is `None`), **`XSWatcher.domain_list_changed()` DOES track and add every stubdomain to `system_state.dom_dict`!** Direct read-only query on live lab `dom0`:
     ```text
     xc: [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0), (6, 0, 0), (218, 0, 0)]
     xs: ['0', '1', '2', '3', '4', '5', '6', '218']
     dom=2 domid=2 name=sys-usb-dm target=147456 static-max=147456 hotplug-max= has_meminfo=no
     dom=4 domid=4 name=sys-net-dm target=147456 static-max=147456 hotplug-max= has_meminfo=no
     ```
     `libxl` writes `/local/domain/<stubdom_id>/domid` during `createWithFlags` while `QMemmanReqHandler` holds `GLOBAL_LOCK` (the `#11121` log `qmemman2.log` likewise shows `add_domain()` for HVM+stubdom pairs `9243/9244`, `9245/9246`, `9247/9248`, `9255/9256`). Dying/zombie domains after `@releaseDomain` have `domain["dying"] == 1`, excluded by `if not domain["dying"]` (`systemstate.py:106`). Thus **`has_unknown_domains()` returns `False` in steady state on Qubes 4.3 even with HVM stubdomains running.**
   - **Non-standard Xen caveat (`EdgeD`):** *If* Xen ever ran a non-dying domain without `/local/domain/<id>/domid` in XenStore (e.g. a custom raw-`xc_domain_create` domain, not present in Qubes 4.3), `XSWatcher` would never add it to `dom_dict`, so `has_unknown_domains()` would stay `True`; if a VM start later failed after `do_balloon` while a balance was postponed (`force_refresh_domain_list = True`), `deferred_balance()` would re-arm every 5 s (`EdgeD: timers_created=7 active_timers=1` over 30 s) until any qube wrote `meminfo`. Optional 1-line hardening: in `has_unknown_domains()`, ignore domains where `self.xs.read("", f"/local/domain/{domid}/domid") is None`.
5. **Stuck-donor follow-up timer (`ntries <= 0`, `systemstate.py:625-642`):**
   - Verified mathematically that a single non-cooperating qube holding `≤ XEN_FREE_MEM_LEFT / 4 = 12.5 MiB` above `last_target` (below `debug_stuck_balance()`'s `no_progress` threshold at `systemstate.py:552`) leaves `≤ 12.5 MiB` unyielded — which on the single 5 s follow-up run gives `total_mem_transfer + abs(total_mem_change) ≤ 25 MiB ≤ 150 MiB` (insignificant) and `mem_change ≤ 12.5 MiB ≤ 15 MiB` (non-urgent), so the follow-up timer terminates cleanly after 1 run.

---

### 2. Adversarial Abuse Audit of the `300 MiB` Growth Bypass & First-`meminfo` Bypass

We tested four adversarial `meminfo` strategies from a compromised qube (`dom 3`, default `maxmem = 4000 MiB`, writing at `10 Hz` over `20 s` = `200` updates on a `32 GiB` host with `dom0` + two asymmetric uncapped qubes `dom 1` [`used=300 MiB`] and `dom 2` [`used=2500 MiB`]):

```text
sawtooth_+305MiB                     -> BASE:  44 bal (176 writes) | V1: 4 bal (16 writes) | R2-485de597: 22 bal (88 writes)
invalid_valid_alt                    -> BASE: 200 bal (700 writes) | V1: 4 bal (14 writes) | R2-485de597:  8 bal (28 writes)
capped_target_under_prefmax_10steps  -> BASE:   8 bal ( 32 writes) | V1: 1 bal ( 4 writes) | R2-485de597:  8 bal (32 writes)
```

1. **Can a malicious qube restore churn at will — worse than today or not? NO (strictly bounded, never worse than today):**
   - On stock `qmemman` (`BASE`), a malicious root user inside any qube can write directly to `/local/domain/<self>/memory/meminfo` alternating low/high or invalid/valid values at `10–100+ Hz` and force an applied balance **on every single write without bound** (`200` balances in `20 s` at `10 Hz`, or `>1000` at `100 Hz`).
   - On Round 2 (`485de597`), `pref_mem(dom) = min(max(1.3 * mem_used, 200 MiB), dom.mem_max)` saturates at `mem_used = dom.mem_max / 1.3` (`3,077 MiB` for default `4,000 MiB` `maxmem`). Because `last_balance_used[domid]` resets upward on every applied balance and decreases never trigger the growth bypass, a malicious qube can force at most:
     $$\left\lfloor \frac{\text{mem\_max} / 1.3}{300\text{ MiB}} \right\rfloor = \left\lfloor \frac{3077}{300} \right\rfloor = 10\text{ growth balances} + 1\text{ timer/reset balance} = 11\text{ balances per } 5\text{ s window } (\approx 2.2\text{ Hz max})$$
     regardless of whether it spams XenStore at `10 Hz` or `1000 Hz`. Alternating invalid (`b"x"`) and valid `meminfo` is even weaker: `last_balance_used` is only updated on *applied* balances (`systemstate.py:591-595`), capping `invalid_valid_alt` at `2` balances per `5 s` window (`0.4 Hz`, `−96%` vs `BASE`).
2. **Factual correction to `notes/qmemman-fix.md` §6 ("capped qube" sentence):**
   - Section 6 states: *"a capped qube's reports do not change any target, so its requests stay insignificant."*
   - In `capped_target_under_prefmax_10steps`, `dom 3` reaches `last_target = 4,000 MiB == mem_max` already at `mem_used = 305 MiB` (`pref_mem = 396.5 MiB`). Yet stepping `dom 3`'s `mem_used` by `+305 MiB` from `305 MiB` up to `3,050 MiB` triggers **8 consecutive immediate balances** under `R2-485de597`, moving `~2.8 GiB` from `dom 2` (`20.6 → 17.8 GiB`) to `dom 1` (`5.15 → 7.94 GiB`) while `dom 3`'s own target stays fixed at `4,000 MiB`!
   - **Why:** In `algo.py:131-166` (`balance_when_enough_mem`), Pass 1 allocates `pref_i * (T / P)` (proportional to `pref_i`), whereas Pass 2 distributes `mem_left = target_nonint - dom.mem_max` **equally** (`mem_left / acceptors_count`, `algo.py:156`). Increasing `pref_mem(dom 3)` while `dom 3` is target-capped shrinks `mem_left` and replaces equal Pass-2 memory with proportional Pass-1 memory across asymmetric uncapped qubes, until `pref_mem(dom 3)` itself hits `mem_max` at `mem_used >= 3,077 MiB`.
   - **Fix / optional hardening:** Correct the §6 sentence to say *"a qube whose `pref_mem` has reached `maxmem` (`mem_used >= maxmem / 1.3`) does not change any target"*. Optionally, changing `systemstate.py:495` from `dom.mem_used - used > MAX_GROWTH_WITHOUT_BALANCE` to `(dom.last_target < dom.mem_max and dom.mem_used - used > MAX_GROWTH_WITHOUT_BALANCE)` prevents a qube that already holds `100%` of its `maxmem` from triggering early surplus reshuffles between other qubes (cutting `capped_target_under_prefmax_10steps` from `8 → 1` balance).

---

### 3. Series Application, Per-Commit Tests, `handle_request()` Loop & Linters

Independently verified on fresh clones in `/dev/shm`:
- **`main` (`73933dd1f5c4` + `git am series-main/0001..0004.patch`):** Clean apply, final tree diff against `b1808ca3` = `0` bytes:
  - Commit 1 (`485de597`): parent+tests `21 failed, 12 passed` → commit `33 passed` (`v1` `be9ed466`+tests: `11 failed, 22 passed`)
  - Commit 2 (`cf89d5a7`, skip unchanged `mem_set`): parent+tests `1 failed, 33 passed` → commit `34 passed`
  - Commit 3 (`f886baf9`, skip `static-max` read when `hotplug-max` set): parent+tests `1 failed, 34 passed` → commit `35 passed`
  - Commit 4 (`b1808ca3`, `serve_requests` `handle_request()` loop): parent+tests `1 failed, 35 passed` → commit `36 passed`
- **`release4.3` (`16d5a7333423` + `git am series-release4.3/0001..0004.patch`):** Clean apply, final tree diff against `48c2a383` = `0` bytes; exact same `21/1/1/1` pre-failures → `33/34/35/36 passed`.
- **Real-thread & static checks:** `timer_realthread.py` `REAL-THREAD CHECK PASS` on `485de597`, `a80f6abb`, `b1808ca3`, and `48c2a383`; `black --check -l 80` clean (`3 files would be left unchanged`); `pylint --rcfile=.pylintrc` `10.00/10` (`0` messages).
