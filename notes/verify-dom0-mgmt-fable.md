# Adversarial verification of `notes/dom0-mgmt.md` — verifier `fable` (anthropic/claude-fable-5-2)

Date: 2026-12-08. Scope: every finding of the report, the three main-branch patches (0001–0003), the
R4.3 patch set, tests, model and evidence traces under `dom0-mgmt/`. My own scripts, traces and the
downloaded upstream log are in `dom0-mgmt/verify-fable/` (11 MB). No lab qube was created, nothing in the
lab was restarted or changed; one temporary file in lab dom0 `/tmp` was removed again.

Evidence tiers used by me (kept apart):
- **REAL-HW (mine)** — read-only sampling inside `disp4869` (user's real machine): `verify-fable/rh/`.
- **REAL-HW (upstream log)** — the debug log the Qubes project lead attached to
  QubesOS/qubes-issues#11121 on 2026-11-04 (`qmemman2.log`, R4.3, qubes-core-dom0 4.3.53, 88 s). I only
  parsed it; I did not observe that machine.
- **LAB-LIVE (mine)** — read-only re-measurements in the shared nested lab dom0 (lab only).
- **UNIT** — the report's pytest files re-run by me on clean `git archive` trees (pre-fix / post-fix).
- **MODEL** — trace-driven replays through the unmodified `qubes.qmemman` code. Not a live test.
- **SOURCE** — code reading.

## Verdict table

| # | Finding | Verdict | Main reason |
|---|---------|---------|-------------|
| 1 | qmemman balance churn | **CONFIRMED-WITH-CORRECTIONS** (problem); proposed fix part 1 **DOWNGRADED**, part 2 numbers **not valid as stated** | Mechanism, formula and real-HW numbers hold and a second real machine supports them. Root cause is incomplete (0.1 % residual erodes the threshold). The "scaled threshold" removes only 17 % of the movement on the one real trace where the pathology is documented. |
| 2 | no-op target rewrites, patch 0001 | **CONFIRMED** (minor corrections) | Tests fail before / pass after; live lab re-check with values; 47 % of all `mem-set` calls in the upstream real log were no-ops. |
| 3 | R4.3 `get_power_state()`, R4.3 patch 0001 | **CONFIRMED-WITH-CORRECTIONS** | Patch correct. Real count is 7 → 3 libvirt calls per running qube, not 6 → 2. Latencies are not reproducible (25 ms now vs 74–90 ms reported). Lab only. |
| 4 | Admin API client over-fetching | **CONFIRMED (source)**, numbers not re-measured | Code as cited. `CurrentState` is ~12 libvirt calls on R4.3, not ~9. |
| 5 | `static-max` re-read, patch 0002 | **CONFIRMED** | Exactly equivalent result; test fails before / passes after. |
| 6 | qmemmand 0.5 s poll, patch 0003 | **CONFIRMED** | Re-measured live: 2.0 wakeups/s, `poll(..., 500)`. Plain `UnixStreamServer`, no `shutdown()` caller. |
| 7 | LVM `lvs` blocks qubesd | **CONFIRMED (source)**, timing not re-measured | Add one caveat: the proposed `await` is a new interleaving point. |
| 8 | qui-domains Stats stream | **UNVERIFIABLE numbers / plausible** | Code as cited; wakeup numbers not re-measured. |
| 9 | 10 Hz poll in device ext | **CONFIRMED (source)** | `qubes/ext/utils.py:254-255`. |

Nothing in the report was refuted outright. No proposed change weakens a security invariant, provided the
conditions listed under finding 1 are met.

---

## Finding 1 — qmemman balance churn

### What I confirmed

**Code (main `73933dd`, identical in release4.3 `16d5a73`).** All cited lines are correct:
`algo.py:127-130` gives `target = int(0.999 × (pref + pref/P × A))` with `A = xenfree' − Σ(pref − actual)`,
so `target_i = 0.999 × pref_i × T/P` with `T = xenfree' + Σ mem_actual`. `T` does not change when a qube's
*usage* changes, so a change `d = 1.3 δ` in one pref moves that qube by `d × T/P × (1 − share)` and all others
by the same total in the other direction. The report's `2 × 1.3 δ × T/P × (1 − share)` is right for qubes
that are not capped at maxmem. I re-ran `model_fanout.py`: the table in the report is reproduced exactly.

**Arithmetic.** All rows of the real-hardware table are internally consistent (e.g. 109 × 60.7 + 111 × 12.7 =
8 026 ≈ 8 030 MiB; 5.15 s / 300 s = 1.72 %; 13 540 s / 8.1 d = 1.9 %).

**Independent real-hardware data (same qube, different times).**
- Datum given to me: 106 target changes in 60 s, 3 778 MiB gross, net +35 MiB, kthread 3.77 % →
  2.26 s / 3 778 MiB = **0.60 ms/MiB**.
- My 90 s sample at 10 Hz: 87 target changes, 3 891 MiB gross, `xen-balloon` 2.37 s (2.6 %) → 0.61 ms/MiB.
- My 60 s sample at 100 Hz: 79 changes (1.32/s), 3 711 MiB, 2.23 s (3.7 %) → 0.60 ms/MiB.
The report's 0.65 ms/MiB is confirmed three times. `meminfo-writer` itself used 0.03–0.05 s per 60–90 s
(negligible), so its re-read loop (`meminfo-writer.c:156-169`) is not a cost.

**A second real machine (upstream log, `verify-fable/parse_qmm.py qmemman2.log 5`):**
```
after first 5 s (daemon start-up excluded): 662 balances, 355 significant, 4.27/s
abs(d used) per meminfo update MiB: median 36 p90 114 max 185
significant balances: domains per request median 8; total_mem_transfer MiB median 495 p10 236 p90 891;
  abs(xenfree-50MiB) MiB median 37
mem-sets in these balances: 2832, unchanged target: 1334 (47%), gross target movement 186693 MiB (2247 MiB/s)
last significant balance: 11 domains with meminfo, T=30.0 GiB P=9.5 GiB T/P=3.16
```
The log has 0 "below pref" and 0 "xenfree too low" decisions and no `do_balloon`: every rebalance came from
the total-transfer branch. 2 247 MiB/s × 0.60 ms/MiB ≈ 1.35 CPU-seconds per second spread over ~8 qubes
(≈ 17 % of a vCPU each). That matches the "xen-balloon takes 20–40 % CPU" in the issue text. This cross-check
mixes the upstream log with the per-MiB cost measured on the user's machine; it is an estimate, not a
measurement.

**The model is valid on real data (MODEL, `replay.py`).** Replaying the 661 recorded meminfo events through
the unmodified algorithm gives 358 significant balances, 2 864 mem-sets, 188 430 MiB; the real log has 354,
~2 832 and ~186 700 MiB. Agreement within about 1 %.

### Corrections

1. **Missed root cause: the `0.999` rounding guard erodes the fixed threshold.** After every balance
   `Σ target = 0.999 × T`, so `xenfree − 50 MiB` settles at `0.001 × T`, and
   `is_balance_req_significant()` adds exactly that term (`systemstate.py:430-433`). The effective threshold
   is `150 MiB − 0.1 % of balanced memory`: ~120 MiB on 32 GB, ~90 MiB on 64 GB, and zero from about
   150 GB (every meminfo update is then "significant" whatever its size). Evidence: upstream log, T = 30.0 GiB,
   measured median residual 37 MiB (predicted 31); MODEL `rhreplay.py`:
   ```
   matched: share 10.4 %, T/P 1.053     T= 68.7 GiB, steady xenfree-50MiB = 70 MiB: significant 93/109, mean own |d target| 70.5 MiB
   same T/P, small machine: share 45 %  T= 15.9 GiB, steady xenfree-50MiB = 16 MiB: significant 32/109
   ```
   The report said "the `|xenfree − 50 MiB|` term probably triggers" without finding why.
2. **"The model does not reproduce that machine" is too pessimistic, and the script's own replay result was
   left out.** `model_fanout.py <rh-meminfo-seq.txt>` prints `significant 1/109` and `3/109` (24 GB / 32 GB,
   everything capped at maxmem). Those numbers are not in the report. With parameters matched to what the trace
   implies (target/pref 1.05; the busy qube's share ≈ 10 %, derived from one event: +43 MiB used → +54 MiB
   target) the model gives 93/109 and 70.5 MiB against the real 109/110 and 60.7 MiB. The implied balanced
   pool (~70 GiB) is my inference from inside one qube; I cannot see that machine's dom0. **Unverified.**
3. **"Machines with more spare RAM churn more" is not monotonic.** Once qubes hit maxmem they stop moving
   (finding 2's regime). The report's own table shows it (32 GB / 6 qubes and 64 GB / ≤10 qubes: 0 MiB).
4. **The 15 MB rule was omitted.** `meminfo-writer.c:88-89` also writes on a 15 000 kB *increase* when
   `1.3 × used > total`, i.e. exactly when a qube is at or below its pref. On the user's machine
   target/(1.3 × used) was 0.993 in my sample, so that rule applies there.
5. **Typical-desktop impact is not shown.** The real-hardware numbers come from one qube running several AI
   agent sessions (own meminfo writes 0.5–0.9/s). The report says so in the body; the ranked table should
   say "one busy qube, one machine" rather than imply a desktop-wide figure. By conservation the other qubes
   together move as much as the busy one, so the whole-machine guest cost there is roughly 2 × 1.2–3.8 % of
   one vCPU, plus Xen and dom0 costs nobody measured.
6. **Link to #9227 is unproven.** It is open and labelled "needs diagnosis"; nothing here shows the same cause.
   The link to #11121 is supported by the log analysis above, with one open point: that log contains 255
   repeated meminfo events with an unchanged value (all "not significant"), and 4 "idle" qubes changing their
   reported usage by a median 68 MiB about once a second each. Neither is explained by the report or by me.
   I tested one candidate (ballooning itself disturbing the reported usage through per-CPU free lists): my
   100 Hz real-HW sample does **not** support it (regression of Δused on Δper-CPU-free 0.15–0.36 instead of ~1;
   isolated foreign target changes: slope −0.02, n = 11).

### The proposed fix

**Part 1, "scaled threshold `max(150 MiB, 2 % of T)`" — DOWNGRADED.** The report's "0 rebalances with a
300–600 MiB threshold" comes from a synthetic ±60 MiB alternation, which any threshold above the per-event
transfer silences by construction. On the real upstream trace (MODEL, `replay.py`):
```
unmodified (150 MiB)             significant 358, mem-sets 2864, gross target movement 188430 MiB
threshold 300 MiB                significant 304,                gross 181345 MiB
threshold max(150 MiB, 2% of T)  thr= 613 MiB: significant 189,  gross 157162 MiB   (-17 %)
threshold 1200 MiB               significant  93,                gross 126135 MiB   (-33 %)
```
Half the rebalances disappear but 83 % of the memory movement stays: the same swings are applied in fewer,
larger steps. At T/P ≈ 3 the gain (1.3 × T/P ≈ 4) is the problem, not the trigger level. On a tight machine
(MODEL, matched to the user's trace) the same threshold leaves 1/109, so it helps only where the gain is low.
It is safe (no qube ended below pref in any replay; the below-pref and low-xenfree fast paths are untouched),
but it is not a fix for #11121.

**Part 2, "shrink only after L seconds" — the −38 %…−90 % figures are not valid as stated.** They come from
filtering one qube's target trace. Memory is conserved: if donors hold, acceptors cannot be raised, or
`do_balance()` sits in its wait loop (`systemstate.py:518-545`, up to 0.5 s under `GLOBAL_LOCK`, which also
blocks VM-start requests) and then marks the donors `slow_memset_react` / `no_progress`. A conserving version
does work in replay (MODEL, `replay2.py`, same real trace):
```
unmodified         rebalances 358 (4.37/s), gross 188430 MiB (2299 MiB/s)
A rate limit 3 s   rebalances  25,          gross  22386 MiB (-88 %)
A rate limit 10 s  rebalances   9,          gross   7807 MiB (-96 %)
B hold 5 s         rebalances  82,          gross  30073 MiB (-84 %), mean used over-statement 309 MiB
B hold 10 s        rebalances  41,          gross  12870 MiB (-93 %), mean used over-statement 369 MiB
```
(A = at most one surplus-only rebalance per N s; B = pref computed from the maximum usage of the last L s.)
These are replays of a recorded sequence on a machine with plenty of surplus; they say nothing about tight
machines and nothing was run live.

**Conditions any such design must meet (not stated in the report):**
- *Starvation.* The hold or rate limit may apply only to surplus-only redistribution. A qube below its pref,
  Xen free memory below the reserve, and `total_available_mem ≤ 0` must bypass it. Design B without that
  bypass withholds `1.3 × (peak − current)` per qube from qubes that need it, for L seconds.
- *VM start.* `do_balloon()` / `algo.balloon()` use `needed_mem()` → `pref_mem()`. If a held pref leaks into
  that path, donors look poorer than they are and a start can fail with "not enough memory" on a tight
  machine. They must keep using the instantaneous pref. The report says `do_balloon` is "unchanged" but does
  not state this dependency.
- *Timer.* qmemmand is purely event-driven. A hold needs a timer to expire, otherwise held memory is released
  only when some qube happens to write meminfo.
- *Abuse by a malicious qube.* `memory/meminfo` is untrusted. A rate limit must be leading-edge with a fixed
  window; a trailing-edge "restart the timer on every event" debounce lets one qube postpone surplus
  redistribution for everyone indefinitely by writing meminfo continuously. A hold lets a qube pin a high pref
  with one spike per L seconds, but it can already report high usage continuously, so that is no new power.
- *Timing channel.* A qube's target already reflects other qubes' usage with ~100 ms latency (upstream log:
  4.3 rebalances/s reach every balanced qube; here 0.65–0.93 foreign target changes/s). Every design above,
  and patch 0001, lowers that event rate and adds no new information flow. Nothing here creates a new channel;
  none of it removes the existing one either, and the report should say that it exists.

---

## Finding 2 — patch 0001 (skip unchanged targets)

- **UNIT, re-run by me** on clean trees: main pre-fix `3 failed, 1 passed`, post-fix `4 passed`; R4.3 pre-fix
  `8 failed, 3 passed`, post-fix `11 passed`; upstream `qubes/tests/qmemman.py` `7 passed` on both patched trees.
- **LAB-LIVE, mine** (30 s `xenstore-watch` with values, 3.3 GiB Xen free): 4 rebalances, each wrote the same
  8 targets (`4177920`, `4079616` ×2, `1519616` ×5). The report's saved trace
  `lab-xenstore-watch-60s-2.txt` contains paths only, so its "all values identical" rested on the dry-run tool.
- **REAL-HW (upstream log):** 1 334 of 2 832 `mem-set` calls (47 %) rewrote an unchanged target; replay with
  the patch: 2 864 → 1 561 mem-sets, identical memory movement. The report undersold this ("no effect on
  machines whose memory is fully distributed"): it also helps the mixed case where some qubes are capped.
- **Patch review.** 4 lines, placed after the wait loop and the paused check, so stuck-domain handling is
  unchanged. `last_target` is set only by `mem_set()` and by `add_domain()` (from xenstore, 16 MiB lower than
  the real last value after a daemon restart), so equality means Xen maxmem, Xen target and xenstore already
  hold this value. The one edge case (a balanced qube with memory == maxmem whose first computed target equals
  the libxl-written one) leaves Xen maxmem at the admin-configured maxmem: no security effect.
- **Security.** Targets, maxmem enforcement and keys are unchanged. A capped qube no longer sees a watch
  event each time *another* qube's usage changes, which slightly reduces an existing side channel.
- **Corrections.** (a) "typical 8–20-qube desktop with 32–64 GB" contradicts the report's own model (100 %
  no-ops only for ≤6 qubes at 32 GB, ≤10 at 64 GB). (b) The remark that a stuck balloon driver "is no longer
  re-kicked" is moot for current Linux: with the balloon kthread an identical target does not change the
  credit, so the thread goes back to sleep; this is from my memory of `drivers/xen/balloon.c`, not re-read
  here. Non-Linux balloon drivers: unverified. (c) The "7.8 GiB free" and "xenfree=2675 MiB" figures are from
  different moments of a shared lab.

## Finding 3 — R4.3 `get_power_state()`

- **Code.** `release4.3` is still at `16d5a73` upstream (fetched now: `git fetch --depth 50 origin
  release4.3`); lines `qubesvm.py:2467-2480` as cited; `main` uses a cached state (`qubesvm.py:2689-2691`).
  No open PR against release4.3 touches this (56 open PRs checked).
- **Correction: 7 → 3, not 6 → 2.** `is_fully_usable()` → `is_qrexec_running()` → `self.xid` →
  `is_running()` → one more `isActive()` (`qubesvm.py:2548`, `:984`, `:2526`). The report's test stubs
  `is_fully_usable`, so it cannot see this. `verify-fable/count_rpc.py` on the real methods:
  ```
  pre-fix : ['isActive', 'state', 'state', 'state', 'state', 'state', 'isActive', 'ID(local,no RPC)']
  post-fix: ['isActive', 'state', 'isActive', 'ID(local,no RPC)']
  ```
  This matches the report's own measurement better than its text does: 28 virtxend context switches per
  single-qube `admin.vm.List` = 7 calls × 4. The saving (4 calls per running qube) is unchanged. By the same
  count `admin.vm.CurrentState` is about 12 calls (50 / 4), not "~9" (finding 4).
- **Correction: the latencies are not reproducible.** LAB-LIVE now (28 qubes, 10 running, same tool):
  ```
  admin.vm.List         dom0          median=25.26 ms / 24.45 ms      (report: 74–90 ms)
  admin.vm.List         sys-firewall  median=3.08 ms                  (report: 8.2 ms)
  admin.vm.CurrentState sys-firewall  median=4.73 ms                  (report: 13.4 ms)
  admin.vm.property.Get sys-firewall  median=0.53 ms                  (report: 1.1 ms)
  ```
  A factor of 3 between two runs in the same shared nested lab. "~40 % of a `qvm-prefs` run" and "≈33 ms
  saved" are lab-only and time-dependent. Nobody measured a libvirt round trip on real hardware; if it is
  ~0.1 ms the saving is a few ms per `admin.vm.List`. The patch was never deployed.
- **Patch.** Minimal and correct; UNIT pre-fix 5 fail / post-fix 7 pass (re-run). One consistent snapshot
  instead of up to five; same exception handling. No security effect. Ranking it third rests on lab
  latencies only; it is a cheap, safe backport candidate with unproven real-world benefit.

## Findings 5 and 6 — patches 0002, 0003

- **0002:** `static_max` is used only in the `elif` after `if hotplug_max`; the result is identical.
  It also saves one read per hotplug qube in every `do_balloon` iteration (VM start path). Test re-run:
  fails before, passes after.
- **0003:** `socketserver.UnixStreamServer` without mixins (`qmemmand.py:319`), so `service_actions()` is a
  no-op and nothing calls `shutdown()`; exit is by signal. LAB-LIVE (mine): thread 3371 in
  `poll(fd, 1, 0x1f4)`, voluntary context switches 422289 → 422309 in 10 s (2.0/s). Test re-run: fails
  before, passes after. `poll_interval=None` is undocumented but is what the selector takes for "block".
  The gain is real and tiny (the dom0 `meminfo-writer` alone makes 10 wakeups/s).

## Findings 4, 7, 8, 9

- **4:** `qubesadmin/app.py:101-105`, `storage.py:90-101`, `disk_space.py:64` as cited. Call counts not
  re-measured.
- **7:** `lvm.py:1007-1010` → `init_cache()` → `subprocess.Popen(...).communicate()` as cited. Caveat for the
  proposal: an `await` inside `admin.vm.volume.Info` / `admin.pool.UsageDetails` lets other Admin API calls
  run between the permission event and the read; the handler must cope with the volume or qube disappearing
  in between.
- **8:** `domains.py:1401-1414` and `app.py:1313` as cited; wakeup figures not re-measured.
- **9:** `ext/utils.py:254-255` as cited.

## Side observation outside this report (for the parent session)

`qubes-linux-utils` **main** (`caf6beb`), `qmemman/meminfo-writer.c:100`:
`if (used_swap_diff > used_swap_change_threshold || prev_used_swap == 0)`. With no swap in use
`prev_used_swap` stays 0, so `memory/swapinfo` is written on every 100 ms poll. Harness around the unmodified
file (`verify-fable/mw/harness.c`):
```
SwapFree=1048572 kB: 50 polls -> memory/meminfo writes: 1, memory/swapinfo writes: 50
SwapFree=948572 kB: 50 polls -> memory/meminfo writes: 1, memory/swapinfo writes: 1
```
That is 10 xenstore writes per second per qube that uses no swap, on main only. R4.3 is not affected
(qubes-utils 4.3.19 here has no `memory/swapinfo` key). Not run live. The report's "writes only on >30 MB
change" is true for 4.3 and not for main.

## Not done

- No patch was deployed anywhere; no live before/after exists for any of them.
- I could not see the dom0 of the user's machine; everything about its balanced pool is inferred.
- Gemini review: not part of this run.
- To re-create the trees I deleted to save disk: `git archive 73933dd qubes` / `git archive 16d5a73 qubes`
  from `work/qubes-core-admin{,-r43}`, then `patch -p1` the files in `patches/`. Tests:
  `PYTHONPATH=work/stub:<tree> python3 -m pytest -p no:cacheprovider work/tests/test_*.py`.
