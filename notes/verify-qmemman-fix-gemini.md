# Adversarial Verification of `notes/qmemman-fix.md` — Verifier `gemini` (`gemini-4-carbon`)

Date: 2026-12-08
Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/qmemman-fix.md`
Reviewed commits & patch:
- `qmemman-fix/qubes-core-admin` branch `perf/qmemman-churn` commit `be9ed4663703` (base: current upstream `main` `73933dd1f5c4`)
- `qmemman-fix/qubes-core-admin` branch `perf/qmemman-churn-r4.3` commit `fd25de8ad6b4` (base: current upstream `release4.3` `16d5a7333423`, v4.3.53)
- `qmemman-fix/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch` (verified byte-identical to `git format-patch -1 be9ed4663703`)

All temporary verification trees and PoCs were run in `/dev/shm` on AWS and deleted immediately (`0` bytes added to AWS disk, `qmemman` in lab `dom0` untouched).

---

## Verdict Table

| # | Sub-claim / Component in `qmemman-fix` | Verdict | Key Reason & Required Corrections |
|---|---|---|---|
| 1 | Significance fix (`is_balance_req_significant`: replace `abs(xenfree - XEN_FREE_MEM_LEFT)` with `abs(total_mem_change)`) | **CONFIRMED** | Mathematically sound: eliminates the `0.001 × T` rounding-margin threshold erosion and all-at-`maxmem` no-op rebalances (`1667 → 0` target writes in live lab) while guaranteeing any assignable Xen free-pool change `> 75 MiB` (or gross transfer `> 150 MiB`) remains significant. |
| 2 | Leading-edge 5 s surplus rate limiter (`is_balance_req_urgent` + `postpone_balance`) | **CONFIRMED-WITH-CORRECTIONS** | Cuts `#11121` rebalances `337 → 17` (`−95%`) and target movement `179.1 → 29.0 GiB` (`−84%`), preserves all urgent fast paths, and prevents malicious `meminfo` spam from deferring others or perpetually bypassing the limit. **Corrections:** (a) newly booted `400 MiB` VMs reporting initial `meminfo` (`pref ≈ 312 MiB < 400 MiB`) inside a 5 s window stay pinned at `400 MiB` for up to `5 s` (undocumented; hidden in live lab because `last_balance_time` was >5 min old); (b) max `GLOBAL_LOCK` wait (`lock_wait_max_ms`, omitted from report tables) rises from `296–602 ms` to `696–995 ms` because coalesced 5 s transfers wait across multiple acceptors. |
| 3 | `qmemmand` deferred-balance timer & `force_refresh_domain_list` concurrency glue (`qubes/tools/qmemmand.py`) | **CONFIRMED-WITH-CORRECTIONS (2 code fixes required before upstream PR)** | Single-lock discipline (`GLOBAL_LOCK`) prevents deadlocks, double balances, and XenStore handle races. **However, two real bugs were found and reproduced:** **(Bug A)** `XSWatcher.domain_list_changed()` never clears `force_refresh_domain_list = False`, and `QMemmanReqHandler.handle()` sets `force_refresh_domain_list = True` even on `set_mem` (`do_balloon_dom` for preloaded disposables) and failed `request_mem` — causing `deferred_balance()` to **never run `do_balance()` on a quiet desktop (stranding gigabytes of freed Xen RAM) while spawning a new `threading.Timer` thread every 5 s forever**; **(Bug B)** `schedule_deferred_balance()` assigns `deferred_balance_timer` *before* `timer.start()`, so a single transient `RuntimeError` permanently kills deferred timers for the lifetime of `qmemmand`. |
| 4 | `qmemman-avail-mem` freshness (`update_avail_mem_file` on skipped/postponed balances) | **CONFIRMED-WITH-CORRECTIONS** | `total_available_mem = T - P` is invariant under surplus postponement, fixing the 3.4 GiB staleness for preloaded disposables (`dvmtemplate.py:570`) and R4.4 `admin.vm.Stats` (`app.py:612`). **Corrections:** (a) prose claims it runs on "every `do_balance()` exit", but the `ntries <= 0` stuck-donor early return (`systemstate.py:608`) skips `update_avail_mem_file()`; (b) unconditional rewrite on unchanged values causes hundreds of redundant tmpfs `open+write+chmod+rename` cycles on duplicate watch events (`255/661` in `#11121`). |
| 5 | Security invariants (dom0 trust boundary, scrubbing, DoS, cross-qube side channels) | **CONFIRMED** | All 4 Brief security invariants hold: no new parsing of qube data, no new privileges/grants, scrubbing untouched, cross-qube `memory/target` channel frequency strictly lowered (`4.3/s → ≤0.2/s` for surplus), leading-edge deadline immune to trailing-edge starvation DoS, and `pref_mem <= mem_max` prevents perpetual urgent-bypass DoS. |
| 6 | Stacking with `dom0-mgmt/patches/` `0001–0003` (`main`) and `0001–0004` (`release4.3`) | **CONFIRMED-WITH-CORRECTIONS** | Semantically complementary: stacking `dom0-mgmt` `0001` cuts `mem_set` calls on `#11121` by a further **44%** (`135 → 76`, eliminating all `59` remaining no-op writes on capped qubes). **Corrections:** (a) `0001` has a trailing-context conflict at `systemstate.py:614` (`git apply` fails; `git am -3` merges cleanly); (b) `dom0-mgmt/work/tests/test_qmemman_noop.py:73` **fails** when stacked because it asserts the pre-fix bug (`is_balance_req_significant == True` when all qubes are at `maxmem`). |
| 7 | Unit tests, replay reproduction, and simulator fidelity (`sim/sim.py`, `replay11121.py`) | **CONFIRMED-WITH-CORRECTIONS** | Unit tests independently verified (`10 failed, 12 passed` pre-fix → `22 passed` post-fix on both `main` and `release4.3`; `pylint` `10.00/10`; `black -l 80` clean), `timer_realthread.py` `PASS`, `#11121` replay numbers reproduced exactly. **Fidelity caveats:** `sim.py` masked Bug A above (`appendleft(("domlist",))` + continuous background `meminfo` + no `do_balloon_dom`), and `replay11121.py` replays backlog-distorted dequeue timestamps (we also identify the true positive-feedback mechanism in `#11121` below, showing static replay is conservative). |

---

## Detailed Adversarial Analysis

### 1. Concurrency & State-Machine Audit (`qubes/tools/qmemmand.py`, `qubes/qmemman/systemstate.py`)

#### What Holds Up
- **No deadlocks:** `GLOBAL_LOCK` (`threading.Lock()`) is the sole lock across `XSWatcher` (main thread), `QMemmanReqHandler` (`UnixStreamServer` request thread), and `deferred_balance` (`threading.Timer` thread). Neither `do_balance()` nor `schedule_deferred_balance()` re-acquires `GLOBAL_LOCK` or `.join()`s another thread.
- **No double surplus balances or lost early wakeups:** Every read/write of `deferred_balance_timer`, `system_state.deferred_balance_time`, and `system_state.last_balance_time` occurs under `GLOBAL_LOCK`.
  - If `XSWatcher` runs an urgent or due balance right as `deferred_balance_timer` wakes up, `do_balance()` sets `self.deferred_balance_time = None` (`systemstate.py:563`), so `deferred_balance()` sees `due is None` (`qmemmand.py:77-78`) and exits without balancing twice.
  - If an urgent balance at `t = 3 s` clears `deferred_balance_time` and a surplus update at `t = 4 s` sets `deferred_balance_time = 8 s` while the original `t = 5 s` timer is still sleeping, at `t = 5 s` `deferred_balance()` sees `due (8.0) <= 5.0` is `False` and calls `schedule_deferred_balance()` (`qmemmand.py:93`), re-arming cleanly for the remaining `3.0 s`. The same path safely handles sub-millisecond early `Timer` wakeups (`now < due`).
- **No XenStore handle race:** `deferred_balance()` never touches `XSWatcher.handle` (`qmemmand.py:117`); it uses only `system_state.xc` and `system_state.xs` under `GLOBAL_LOCK`, identical to `QMemmanReqHandler`.
- **Timer firing after a domain disappears:** `deferred_balance()` captures no `domid`; it recomputes from `system_state.dom_dict`. In the narrow race where a domain dies in Xen milliseconds before `deferred_balance()` wins `GLOBAL_LOCK` ahead of `@releaseDomain`, `mem_set()` catches `xc.Error` (`systemstate.py:193-199`, existing upstream behavior) and `@releaseDomain` removes the domain immediately afterward (with redistribution of its share delayed by at most one 5 s window, `XSWatcher.domain_list_changed` filtering any empty `/local/domain/<id>/memory` node via `/local/domain/<id>/domid` at `qmemmand.py:153-158`).
- **Daemon shutdown:** `deferred_balance_timer.daemon = True` (`qmemmand.py:69`); `systemd` stops `qubes-qmemman` via `SIGTERM` (`SIG_DFL`), terminating the thread group cleanly.

#### Bug A (MUST FIX): `force_refresh_domain_list` Wedges `deferred_balance()` in an Infinite 5 s Timer Loop and Strands Freed Xen RAM

Inspecting all accesses to `force_refresh_domain_list` in `qubes/tools/qmemmand.py`:
1. `QMemmanReqHandler.handle()` (`qmemmand.py:242-247`) sets `force_refresh_domain_list = True` on **every** client disconnect where `got_lock == True` — not only after a successful `do_balloon()` (VM start), but also after:
   - `qmemman_client.set_mem({self.xid: 0})` (`do_balloon_dom`, called by `qubes/vm/dispvm.py:762` right before **pausing** every preloaded disposable — which **never** creates a domain, and pausing fires neither `@introduceDomain` nor `meminfo_changed`), and
   - failed `qmemman_client.request_mem(...)` (`do_balloon` returning `False` → `QubesMemoryError` at `qubes/vm/qubesvm.py:2406`, or `libvirt` `createWithFlags` failing after `do_balloon` returned `True` — where **no** domain is introduced).
2. Even when a VM **does** start normally and `@introduceDomain` (or later `@releaseDomain`) runs `XSWatcher.domain_list_changed(refresh_only=False)` (`qmemmand.py:126-188`), **`domain_list_changed()` never sets `force_refresh_domain_list = False`**! Upstream only cleared `force_refresh_domain_list = False` inside `XSWatcher.meminfo_changed()` (`qmemmand.py:202-204`).
3. With the patch, `deferred_balance()` checks (`qmemmand.py:79-84`):
   ```python
   if force_refresh_domain_list:
       # XSWatcher must refresh the domain list first, try later
       system_state.deferred_balance_time = (
           time.monotonic()
           + qubes.qmemman.systemstate.MIN_SURPLUS_BALANCE_INTERVAL_S
       )
   ```
   and calls `schedule_deferred_balance()` (`qmemmand.py:93`).

**Consequence:** Whenever a preloaded disposable finishes booting (`set_mem` + pause), a fixed-memory VM (`maxmem=0`, e.g. `sys-net`/`sys-usb`/PCI HVM, which runs no `meminfo-writer`) starts, a VM start fails, or a VM starts and another VM shuts down inside a 5 s window while remaining qubes are idle (not crossing 30 MB `meminfo` steps):
- `force_refresh_domain_list` remains `True` even after `domain_list_changed()` has already refreshed the domain list;
- `deferred_balance()` **never executes `do_balance()`**, leaving postponed surplus or gigabytes of freed Xen memory stranded indefinitely until a qube happens to write `memory/meminfo`; and
- `deferred_balance()` **spawns a brand-new OS `threading.Timer` thread every 5 seconds forever** (`0.2` thread creations/s on an idle desktop).

**Deterministic reproduction against patched `be9ed466` (`qubes.tools.qmemmand` + `qubes.qmemman.systemstate`):**
```text
Initial targets (MiB): {'0': 4096, '1': 6058, '2': 6058}
PoC A1 after set_mem({2:0}) + close: resp= b'OK\n' force_refresh_domain_list= True xen_free_MiB= 4929
PoC A1 after @releaseDomain at t=1002: target_writes= [] force_refresh_domain_list= True deferred_due= 1005.0 timers_armed= 1 xen_free_MiB= 6229
PoC A1 after 6 timer firings (t= 1030.0 ): target_writes= [] still_spawning_timers= 1 next_due= 1035.0 stranded_xen_free_MiB= 6229 dom1_target_MiB= 6058
```
Here `6,229 MiB` sits free in Xen while uncapped `dom 1` (`mem_max = 12,000 MiB`) stays stuck at `6,058 MiB` across 30+ s of 5 s timer firings.

**Minimal fix for Bug A:**
1. In `XSWatcher.domain_list_changed()`, clear `global force_refresh_domain_list; force_refresh_domain_list = False` right after updating `created`/`destroyed` (both `refresh_only=True` and `refresh_only=False` hold `GLOBAL_LOCK` and have just refreshed the domain list).
2. In `QMemmanReqHandler.handle()`, only set `force_refresh_domain_list = True` when `do_balloon(memory)` actually ran and returned `True` (never on `do_balloon_dom`, `FAIL`, or `INVALID_ARG`).
3. In `deferred_balance()`, if `force_refresh_domain_list` is still `True` 5 s later (which can then only happen if `do_balloon` returned `True` and `libvirt` failed before `xc_domain_create`), check `{str(d["domid"]) for d in system_state.xc.domain_getinfo()} <= set(system_state.dom_dict)`: if Xen has no un-introduced domain, clear `force_refresh_domain_list = False` and run `do_balance()`.

#### Bug B (SHOULD FIX): `schedule_deferred_balance()` Sets `deferred_balance_timer` Before `timer.start()`

In `qubes/tools/qmemmand.py:66-70`:
```python
deferred_balance_timer = threading.Timer(
    max(0.0, due - time.monotonic()), deferred_balance
)
deferred_balance_timer.daemon = True
deferred_balance_timer.start()
```
If `deferred_balance_timer.start()` raises a transient `RuntimeError` (`can't start new thread`), `XSWatcher`'s `except:` logs it, **but `deferred_balance_timer` remains permanently non-`None`**, so every subsequent `schedule_deferred_balance()` hits `if due is None or deferred_balance_timer is not None: return` and **silently never arms a timer again**:
```text
PoC B after transient Timer.start() failure: deferred_balance_timer is None?: False recovery timer started?: False
```
**Fix:** Bind a local `timer = threading.Timer(...)`, call `timer.start()`, and assign `deferred_balance_timer = timer` *after* `.start()` succeeds.

---

### 2. Starvation, Urgency & Latency Edge Cases

1. **Urgent bypass & fresh data (`systemstate.py:408-427, 460-488, 550-563`):**
   - `do_balance()` calls `refresh_mem_actual()`, `clear_outdated_error_markers()`, and `xenfree = get_free_xen_mem()` immediately before `algo.balance()`, `is_balance_req_urgent()`, and `postpone_balance()`. `XSWatcher.meminfo_changed()` reads the live XenStore value on dequeue rather than buffering stale values.
   - All three urgent/deficit conditions bypass `postpone_balance()` immediately:
     - `XEN_FREE_MEM_LEFT - xenfree > 15 MiB` (`xenfree < 35 MiB`),
     - any domain with `0 < last_target < pref` gaining `> 15 MiB` (`dom0` included, with `DOM0_MEM_BOOST = 350 MiB` inside `pref_mem()`), and
     - `total_available_mem <= 0` (`balance_when_low_on_mem` regime).
   - Leading-edge deadline `due = last_balance_time + 5` is set once (`if self.deferred_balance_time is None: self.deferred_balance_time = due`), so continuous `meminfo` flooders cannot push `due` back.

2. **Undocumented regression — newly started `400 MiB` VM booting inside a 5 s deferred window (`PoC C`):**
   - Default Qubes AppVMs/DispVMs start with `memory = 400 MiB`, `maxmem = 4000 MiB` (`last_target ≈ 400 MiB`, guest `MemTotal ≈ 384 MiB`).
   - When `qubes-meminfo-writer.service` (`Before=systemd-user-sessions.service`) reports its first `meminfo` during early boot, guest usage is typically `200–250 MiB` (`pref = 1.3 × 240 = 312 MiB < last_target = 400 MiB`).
   - Because `last_target (400 MiB) > pref (312 MiB)`, `is_balance_req_urgent()` returns `False`! If any surplus balance occurred in the preceding 5 s (the normal state on an active desktop), `postpone_balance()` **delays expanding the new VM from `400 MiB` to its `1.5–3 GiB` balanced share by up to `5.0 s`**:
     ```text
     base  N=None: VM 50 first meminfo ~11.35s, expanded >450MiB at t=12.31s (delay ~0.96s after unpause), final target=2002 MiB
     full  N=5   : VM 50 first meminfo ~11.35s, expanded >450MiB at t=15.50s (delay ~4.15s), final target=2002 MiB
     ```
   - Why the live lab test (`§5`, `pb-qmm-2`) did not hit this: all other lab qubes sat at `maxmem`, so `last_balance_time` was >5 minutes old (`now >= due`).
   - Impact & mitigation: once the booting guest's usage exceeds `~296 MiB` (`1.3 × 296 > 384 MiB`), `meminfo-writer`'s 15 MB rule fires and `is_balance_req_urgent()` expands it immediately, so steady growth does not swap; however, a burst allocation of `>130 MiB` within `<200 ms` during early app startup has less headroom than today. Recording whether a domain has received its initial post-`meminfo` balance (e.g. `first_meminfo = dom.mem_used is None` in `refresh_meminfo`) and bypassing `postpone_balance()` once per domain boot would preserve today's instant boot expansion at cost of 1 balance per VM start.

3. **Omitted tail-latency metric — `lock_wait_max_ms` increases while mean/p95 drop:**
   - `sim/sim.py:409` computes `lock_wait_max_ms`, which `results/*.json` records, but `sim/tables.py` and `notes/qmemman-fix.md` report only `mean / p95`. Extracting `lock_wait_max_ms` from `results/*.json`:
     - `#11121` (1 GiB/s balloons): mean `111.8 → 36.1 ms`, p95 `353.6 → 334.8 ms`, **max `601.7 → 798.9 ms`** (`stuck_balance`: `0 → 6`)
     - `grow+1GiB/2s 32G`: mean `110.6 → 17.0 ms`, p95 `282.8 → 119.5 ms`, **max `601.4 → 995.2 ms`** (`stuck_balance`: `0 → 1`)
     - `grow+1GiB/2s 16G`: mean `65.1 → 9.7 ms`, p95 `177.4 → 51.2 ms`, **max `295.6 → 696.3 ms`**
   - Cause: coalescing 5 s of surplus changes creates larger per-balance transfers across multiple acceptors, and `do_balance()` sleeps up to `5 × 0.1 s = 0.5 s` *per acceptor* while holding `GLOBAL_LOCK`. The report should state this `~0.8–1.0 s` worst-case lock-hold trade-off alongside the `−68%…−85%` mean wait improvement.

---

### 3. Mathematical Verification of the New Significance Test

Let $\Delta_i = \text{memset}_i - \text{last\_target}_i$. The new test (`systemstate.py:447-455`) checks:
$$S = \sum_i |\Delta_i| + \left|\sum_i \Delta_i\right| > 150\text{ MiB}$$
after `is_balance_req_urgent()` has already returned `False` (so `xenfree >= 35 MiB` and no domain below `pref_mem` gains `> 15 MiB`).
- By the triangle inequality, $\sum_i |\Delta_i| \le S \le 2 \sum_i |\Delta_i|$.
- Whenever $S \le 150\text{ MiB}$:
  1. Gross target movement across the entire host is guaranteed $\sum_i |\Delta_i| \le 150\text{ MiB}$.
  2. For pure distribution of free Xen memory ($\Delta_i \ge 0$ for all $i$, e.g. after a qube shutdown, failed VM start, or `do_balloon_dom` shrink), $S = 2 \sum_i \Delta_i$, so **any assignable Xen free-pool surplus $> 75\text{ MiB}$ yields $S > 150\text{ MiB}$ and IS significant**.
  3. Unassignable Xen free memory (all domains at `mem_max`, $\Delta_i = 0 \implies S = 0$) and `algo.balance()`'s intentional `0.1%` rounding margin (steady state $\Delta_i = 0 \implies S = 0$) no longer trigger perpetual rebalances.
- Therefore, the significance formula itself **cannot** strand >75 MiB of assignable memory in Xen free pool after a qube shutdown or failed VM start (any stranding on an idle host comes solely from Bug A in `qmemmand.py`).

---

### 4. `qmemman-avail-mem` Freshness

- In `algo.py:246-255`, `total_available_mem = xen_free_mem - sum(pref_i - mem_actual_i) = T - P`. Because postponing a surplus-only balance conserves $T$, writing `update_avail_mem_file(xenfree)` on skipped/postponed exits (`systemstate.py:560`) records the exact `total_available_mem` needed by preloaded disposables (`qubes/vm/mix/dvmtemplate.py:570`) and R4.4 `admin.vm.Stats` (`qubes/app.py:612`). All callers hold `GLOBAL_LOCK`, so `.tmp` atomic replacement (`systemstate.py:621-625`) cannot race.
- **Minor corrections:**
  1. Contrary to Summary #3 and §2.1 #4 (*"written on every `do_balance()` exit"*), the slow-donor abort path (`ntries <= 0`, `systemstate.py:608`) returns without calling `update_avail_mem_file()`.
  2. Calling `update_avail_mem_file()` unconditionally on every skipped decision rewrites `/var/run/qubes/qmemman-avail-mem` (`open` + `write` + `chmod` + `replace` on tmpfs) even when `total_available_mem` is byte-for-byte unchanged (e.g. `255` duplicate `meminfo` events in `82 s` on `#11121`). Caching `_last_avail_mem` on `SystemState` and skipping unchanged writes would avoid redundant syscalls and `mtime` bumps.

---

### 5. Security Verification (Hard Invariants 1–4)

- **Invariant 1 (untrusted qube input):** Only `memory/meminfo` is read from guests, parsed by the unchanged digits-only `algo.sanitize_and_parse_meminfo()`. `memory/target`, `static-max`, and `hotplug-max` remain dom0-owned `(n0,r<domid>)`. No new keys, grants, or privileges.
- **Invariant 2 (no disabled features, no new cross-qube channel):** Guest and Xen page scrubbing (`scrub_pages=1`) are untouched. Cross-qube target updates (`memory/target`) are strictly coarser and rarer (`≤ 0.2 Hz` for surplus vs `4.3 Hz` on `#11121`, and `0` on `0.001 × T` / all-at-`maxmem` noise). Even if stacked with `dom0-mgmt` `0001` where a `maxmem`-capped spy qube actively drops its `meminfo` to probe whether another qube balanced in the last 5 s, that yields `≤ 0.2 Hz` — strictly less than the `1–10 Hz` passive channel the same qube already gets today by sitting below `maxmem`.
- **Malicious-qube DoS resistance:**
  - *Cannot defer others' surplus:* `deferred_balance_time` is fixed leading-edge (`last_balance_time + 5 s`), verified in `stress.py` (`busy writer 16G`: `0.71 s ≤ 5 s`).
  - *Cannot stay perpetually urgent:* To trigger `is_balance_req_urgent()`, a qube must satisfy `last_target < pref_mem(dom)` with `mem_change > 15 MiB`. Because `pref_mem(dom) <= dom.mem_max` (`algo.py:60`), each urgent step strictly increases `last_target` (multiplied by `0.999 × T/P`, or `+>15 MiB` near `T/P ≈ 1`) until `last_target == dom.mem_max` (2–4 steps at `T/P ≈ 2–3`), after which `last_target < pref_mem` is impossible and any downward reset is rate-limited for a full 5 s — strictly weaker DoS power than stock `qmemman` (which rebalances on every alternating write forever).

---

### 6. Stacking with `dom0-mgmt/patches/` `0001–0003` (`main`) and `0001–0004` (`release4.3`)

Tested directly on temporary clones of `perf/qmemman-churn` and `perf/qmemman-churn-r4.3`:
1. **Git application:** `dom0-mgmt` `0002` and `0003` (and R4.3 `0001`, `0003`, `0004`) apply cleanly. `dom0-mgmt` `0001` (`R4.3` `0002`, skip unchanged `mem == dom.last_target`) **fails plain `git apply`** because `qmemman-fix` changed `xenfree = self.get_free_xen_mem()` two lines below `self.mem_set(domid, mem)` to `self.update_avail_mem_file(self.get_free_xen_mem())`, breaking 3-line trailing context; **`git am -3` auto-merges cleanly** on both `main` and `release4.3`.
2. **Combined quantitative benefit (`#11121` replay, independently run):**
   ```text
   full          N=5 inst=False rebal= 17 memsets= 135 noop=  59 xs_writes= 135 gross_GiB= 28.95
   full_skip0001 N=5 inst=False rebal= 17 memsets=  76 noop=   0 xs_writes=  76 gross_GiB= 28.95
   ```
   Stacking `dom0-mgmt` `0001` eliminates the **59 remaining no-op `mem_set` calls (44%)** targeting `maxmem`-capped domains (`dom0` + 3 capped VMs) inside applied balances.
3. **Test-suite conflict when stacked:** Running `dom0-mgmt/work/tests/test_qmemman_noop.py` on the stacked tree **fails** at line 73 (`assert ss.is_balance_req_significant(reqs, xenfree)`) because `test_qmemman_noop.py` uses an all-at-`maxmem` fixture that `qmemman-fix` deliberately makes insignificant (`False`). When both patches are combined, `test_qmemman_noop.py` must use a mixed fixture (one capped qube + two uncapped qubes exchanging `>150 MiB`).

---

### 7. Independent Test/Replay Verification & Model Fidelity Audit

- **Upstream status verified (2026-12-08):** `origin/main` is `73933dd1f5c4`, `origin/release4.3` is `16d5a7333423` (`4.3.53`). Checked all 56 open `QubesOS/qubes-core-admin` PRs and `QubesOS/qubes-issues#11121` (still `open`, 22 comments; paused-domain exclusion `d9fb667` is already in `4.3.53` and did not stop the churn).
- **Unit tests & linters re-run on clean `git archive` trees:**
  - Pre-fix `main` (`73933dd1` + new tests): `10 failed, 12 passed`
  - Post-fix `main` (`be9ed466`): `22 passed`
  - Pre-fix `release4.3` (`16d5a733` + new tests): `10 failed, 12 passed`
  - Post-fix `release4.3` (`fd25de8a`): `22 passed`
  - `sim/timer_realthread.py`: `REAL-THREAD CHECK PASS`
  - `pylint --rcfile=.pylintrc` on `systemstate.py`, `qmemmand.py`, `tests/qmemman.py`: **`10.00/10`**; `black --check -l 80`: **clean**; `mypy`: **0 errors** in touched files (only missing external `xen.lowlevel` stubs).
- **Note on patch export path:** The patch is at `qmemman-fix/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch`, not yet copied into `/srv/qubes-lab/runs/perf-broad-20261208/patches/qubes-core-admin/`.
- **Simulator & `#11121` replay fidelity audit:**
  1. `sim/sim.py:362` queues `"domlist"` via `appendleft` (ahead of queued `"meminfo"` watches, opposite to the `#1389` XenStore FIFO order), never simulates `do_balloon_dom` or failed `do_balloon`, and in `stress.py` always runs oscillating background qubes that clear `force_refresh_domain_list` via `meminfo` within `<0.5 s` — which is why `sim.py` missed Bug A.
  2. `replay11121.py` injects `refresh_meminfo` *dequeue* timestamps from `qmemman2.log` (which lagged behind actual guest writes due to `64.1 s` of `GLOBAL_LOCK` wait-loop sleeps, producing `255/661` duplicate-value events). Furthermore, correlating `mem-set` and `refresh_meminfo` timestamps in `qmemman2.log` alongside `qubes-linux-utils/qmemman/meminfo-writer.c:70-76` (`used_mem = DomTotal - Buffers - Cached - MemFree ...` where `DomTotal` is read from `xen_memory0/info/current_kb`) explains the previously unsolved `#11121` "4 idle qubes oscillating ~73 MiB/s" pathology: at `T/P = 3.16` (`4.1×` loop gain), `130–340 MiB` hotplug target jumps cross 128 MiB Linux memory-hotplug section boundaries where `current_kb` updates before `online_pages` adds pages to `MemFree` (e.g. `dom 9249` `00:29:58,740–59,591`: `mem-set` up `3589 → 4194 MiB` drives phantom `meminfo` `445,952 → 540,508 → 593,756` KiB, then `00:30:02,759–02,882` `mem-set` down drives `558,612 → 495,124` KiB). Because a 5 s rate limit lets hotplug `online_pages` settle and breaks that positive-feedback loop, replaying the recorded phantom spikes exogenously in `replay11121.py` is **conservative** (real-hardware `#11121` improvement should be at least as large as the modelled `−95%` rebalances / `−84%` movement, pending real-hardware validation).
