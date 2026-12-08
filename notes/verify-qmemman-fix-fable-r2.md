# Adversarial verification, round 2, of `notes/qmemman-fix.md` — verifier `fable-r2` (anthropic/claude-fable-5-2)

2026-12-08. Reviewed: fix `485de597` (main 73933dd) / `a80f6abb` (release4.3 16d5a73) and the series
`cf89d5a7`, `f886baf9`, `b1808ca3` (main) / `ed250000`, `56e62f80`, `48c2a383` (release4.3); the five
fixups on `perf/qmemman-churn-dev`; the round-2 changelog and claims of the report. I reviewed round 1
(`notes/verify-qmemman-fix-fable.md`). Everything I ran is in
`aws:/srv/qubes-lab/runs/perf-broad-20261208/verify-qmemman-fix-fable-r2/` (`README.txt` there).
Lab dom0 access was read-only (three queries: domain lists, one `/proc` sample of the running qmemmand,
the Python `socketserver` source). Nothing was stopped, started, installed or created in the lab.

## Short version

All four round-1 findings are closed, and I could not reopen them: my three reproducers pass on the final
trees and fail on the round-1 tree, and my growth-starvation seeds give the report's table digit for
digit. The series applies with `git am` to fresh GitHub clones of both branches and every commit's test
fails on its parent and passes on the commit.

Round 2 introduced one new weakness and left three small ones:

1. **New: one qube can switch the 5 s rate limit off for the whole machine, at no cost to itself.**
   The growth bypass compares the raw number a qube writes to `memory/meminfo`. A qube that writes an
   ever larger number keeps "some qube grew by more than 300 MiB" true, so every other qube's rebalance
   is applied at once again. Measured: 13 → 122 applied balances per minute, today's code 131. This is
   **not worse than today**, but it removes the patch's benefit, and the report's sentence that a capped
   qube cannot do this is wrong. A 3-line clamp (compare the growth capped at the qube's maxmem) closes it
   in my test (back to 13) without changing the starvation results.
2. The timer still loops every 5 s without balancing while Xen has a non-dying domain that qmemman does
   not know and the flag is set. In normal operation that state lasts only while another qube is being
   destroyed; it ends at the next domain or meminfo event. Low.
3. `has_unknown_domains()` is called in the timer thread outside any `try`. If the hypercall fails, the
   postponed balance waits for the next event. Low.
4. Series commit 2 can skip the very first `mem_set()` of a new qube, so qmemman never sets that qube's
   Xen memory limit until its target changes. No impact demonstrated. Low.

**Recommendation: do not send upstream as final yet.** Fix point 1 (or restate the security claim), then it
is fit for a draft PR. It should not be called a measured improvement before the real-hardware test
below: the round-2 code has never run on a real Xen, not even in the lab, and nobody has run any version
on real hardware.

## What I ran

| what | result | tier |
|---|---|---|
| `git am` of `series-main/` and `series-release4.3/` on fresh shallow clones from github.com (tips 73933dd / 16d5a73, unchanged today) | applies; tree after each of the 4 commits identical to the branch commits (`1ba6aa64…` main, `d3cca188…` r4.3) | git |
| pytest per commit, parent + the commit's test file → commit, both branches (`percommit.sh`) | 21 failed → 33 passed; 1 failed → 34; 1 failed → 35; 1 failed → 36; the single failing test is the commit's own each time | UNIT, re-run |
| whole test file 8 times, each of the 36 tests alone, reversed order, `python3 -m unittest` | all pass | UNIT |
| `black -l 80 --check`, `pylint --rcfile=.pylintrc` on the 3 files, both branches | clean, 10.00/10 (black 26.12 from pip, not the CI's pinned version). `mypy` not run. | lint |
| my round-1 reproducers `adv_a` (timer start fails), `adv_b` (flag polling), `adv_f` (avail file) on v1 / final / series, main and r4.3 | v1 reproduces all three defects; final and series: all three gone | THREAD / UNIT-style |
| my round-1 growth cases, my round-1 harness, final and series added (`mystress-r2.txt`) | regression gone, see item 3 | MODEL |
| implementer's `starvation.py` (round-2 harness, 10 cases, 6–8 seeds), variants rebuilt by me from git and compared byte for byte with the commits | identical to the report's §4.3 table | MODEL, re-run |
| `replay11121.py`, `replay_rh.py`, `stress.py` (round-2 harness) | report's numbers reproduce (337 → 17 rebalances, 2696 → 135 / 76 writes, lock held 82 → 13 %, wait max 602 → 799 ms; busy-qube writes 184 → 25, 294 → 59; quiet cases) | MODEL, re-run |
| real threads `adv_c_stress.py` on the series tree, 8 runs with spare memory + 8 in the low-memory regime | no hang, no exception, lock free, min Xen free ≥ 53 MiB; spare-memory runs end with nothing pending | THREAD |
| implementer's `timer_realthread.py` on v1 / final / series / series-r4.3 | FAIL / PASS / PASS / PASS | THREAD |
| new: `adv_g` (bypass abuse), `adv_h` (flag and unknown domains), `adv_i` (avail file with slow balloons), `adv_j` (request server), `adv_k` (first `mem_set`, huge meminfo) | see items below | UNIT-style, real modules, fake Xen and clock |
| lab dom0, read-only | stubdomains are known to qmemman; stock request thread wakes 2×/s | LAB read-only |

Evidence limits: every behavioural result here is on the real Python modules against a fake Xen. None of
it is a live test of the patched daemon.

## Verdict table

| # | Round-2 item | Verdict |
|---|---|---|
| 1 | `force_refresh_domain_list` rework (round-1 defect 4b, Gemini bug A) | **CONFIRMED-WITH-CORRECTIONS** — closed; two low residuals |
| 2 | Timer `start()` failure (round-1 defect 4a, Gemini bug B) | **CONFIRMED** — closed |
| 3 | 300 MiB growth bypass (round-1 claim 3) | **CONFIRMED-WITH-CORRECTIONS** — starvation regression closed; bypass can be held open by one qube; security sentence wrong |
| 4 | First-meminfo bypass (Gemini 3) | **CONFIRMED** — bounded as stated |
| 5 | `qmemman-avail-mem` (round-1 claim 5) | **CONFIRMED** — closed |
| 6 | `handle_request()` loop instead of `poll_interval=None` | **CONFIRMED** |
| 7 | Series and stacking | **CONFIRMED-WITH-CORRECTIONS** — applies, tests pass; commit 2 skips a new qube's first `mem_set()` in a corner case |
| 8 | Numbers in the report | **CONFIRMED** as MODEL / UNIT tiers |
| 9 | Security argument | **CONFIRMED-WITH-CORRECTIONS** — no invariant broken; "no qube can force more than today" holds only as an upper bound |
| — | Overall | **Not ready as final. Draft PR after fixing item 3; real-hardware A/B before any performance claim.** |

---

## 1. `force_refresh_domain_list` rework. CONFIRMED-WITH-CORRECTIONS

Code (`qmemmand.py` of `b1808ca3`): the flag is set only when `do_balloon()` returned true (`:266-268`,
`:287-289`), cleared by every `domain_list_changed()` (`:192-193`), and the timer waits only when the flag
is set **and** `has_unknown_domains()` (`:78`); otherwise it clears the flag and balances (`:85-88`).

Why that is safe for #1389: the handler holds `GLOBAL_LOCK` until qubesd closes the socket, and qubesd
closes it only after `createWithFlags()` returned (`qubesvm.py:1595-1643`), so the qube and its stubdomain
exist in Xen and xenstore before anyone else can balance. `request_mem` has one caller
(`qubesvm.py:1573`); `set_mem` (`dispvm.py:762`) never creates a domain. If Xen runs no domain missing
from `dom_dict`, the list is as complete as a refresh would make it.

Paths asked about (`results/adv_h_unknown.txt`, real watcher + handler + timer, 16 GiB, quiet system):

```
[v1]    H2 failed start, balance postponed before, 120 s quiet   free 2149 MiB | applied 0 | timer runs 24 | flag True
[final] H2 failed start, balance postponed before, 120 s quiet   free   87 MiB | applied 1 | timer runs  1 | flag False
[final] H1 failed start, nothing postponed, 120 s quiet          free 2148 MiB | applied 0 | timer runs  0 | flag True
[base]  H1 failed start, nothing postponed, 120 s quiet          free 2148 MiB | applied 0 | timer runs  0 | flag True
[final] H3 no-meminfo qube+stubdom started, before @introduceDomain  applied 0 | timer runs 1 | timers pending 1
[final] H3 ... after @introduceDomain, 120 s quiet               free   70 MiB | applied 1 | timer runs  2 | flag False
```

- **VM start that fails after `do_balloon()`** (storage, `domain-pre-spawn` or libvirt error): if a balance
  was postponed, the timer hands the memory out after one interval (v1: never, 24 timer threads). If
  nothing was postponed, which is the usual case on a quiet desktop, the memory stays in Xen free memory
  until the next meminfo event, exactly as today (`base` line). Not a regression, and VM starts can use
  that memory at once. The report's §4.4 wording ("with a balance postponed") is accurate; "today leave it
  free until the next meminfo update" still applies to the patched daemon in the H1 case.
- **Qube that never writes meminfo** (PCI qube, `maxmem=0`, balancing disabled, HVM without agent): H3.
  One 5 s wait if the timer fires before the watcher handled `@introduceDomain`, then the balance runs and
  no timer is left. My round-1 scenario is closed.
- **Stubdomains: the premise is refuted.** They are not unknown to qmemman. `domain_list_changed()` adds
  every `/local/domain/<id>` that has a `domid` node, and stubdomains have one. Lab dom0, read-only, with
  `sys-usb-dm` (2) and `sys-net-dm` (4) running:
  ```
  xenstore-known: ['0','1','2','3','4','5','6','218','284','285']    xen: the same 10 domids, none dying
  has_unknown_domains() would be: False
  2 meminfo= None target= b'147456' static-max= b'147456'
  ```
  They sit in `dom_dict` with `mem_used = None`, are never balanced, and do not make the timer wait.
- **dom0:** has `/local/domain/0/domid` in the lab, so it is known. (On a system where that node were
  missing dom0 would not be balanced today either.)

**Residual 1a — the endless timer still exists for one state (low).** Flag set, and Xen keeps a
non-dying domain that is not in `dom_dict`:

```
[final] H4 persistent unknown Xen domain, 300 s quiet    free 279 MiB | applied 0 | timer runs 60 | timers pending 1 | flag True
[final] H4 ... then one meminfo event + 10 s             free  72 MiB | applied 1 | timer runs 61 | timers pending 0 | flag False
```

When it can happen: libxl removes `/local/domain/<id>` before it calls `xc_domain_destroy()`
(`libxl_domain.c:1596` then `:1637`), and Xen reports `dying` only once the domain is dead
(`xen/common/domctl.c:99`, `DOMDYING_dead`). So a qube that is being torn down is "unknown and not dying"
for the length of its teardown if the list was refreshed in between. I reproduced that as H5: one 5 s
retry, then `@releaseDomain` clears the flag and the balance runs. A zombie domain is flagged dying and
ignored. I found no normal state in which it persists; if one exists, the cost is a timer thread every
5 s and the postponed surplus waiting for the next meminfo event, which is the v1 behaviour limited to
that state. A retry cap (for example give up after 3 waits) would bound it.

**Residual 1b — unguarded hypercall in the timer thread (low).** `has_unknown_domains()` at `:78` is
outside the `try` at `:87`. If `xc.domain_getinfo()` raises:

```
[final] H6 deferred_balance() raised OSError('hypercall failed') out of the timer thread; lock held: False,
        timer global: None, deferred_balance_time set: True
[final] H6 ... 60 s quiet after the error went away   free 679 MiB | applied 0 | timer runs 1 | timers pending 0
[final] H6 ... then one meminfo event + 10 s          free  75 MiB | applied 1
```

The lock is released and the next event recovers, so it degrades to today's behaviour. v1 had no hypercall
there. Move the check inside the `try`.

## 2. Timer `start()` failure. CONFIRMED

`schedule_deferred_balance()` assigns the global after `start()` (`:66-69`); the re-arm in the timer is in
a `try` (`:93-98`). My round-1 reproducer:

```
v1:    deferred_balance_timer after failed start: <FailingTimer(...)>   1 s later ...: writes 0 ... (False, True, 420)
final: deferred_balance_timer after failed start: None                  1 s later ...: writes 4 ... (False, False, 0)
```

Same on series and both r4.3 trees. When the failure happens inside the timer thread and the system is
quiet, the postponed balance waits for the next event; the report says so.

## 3. Growth bypass. CONFIRMED-WITH-CORRECTIONS

**The round-1 regression is closed.** Round-1 harness and round-2 harness agree, same machines and seeds:

```
16G 6q +2GiB/2s (1 GiB/s)   base  mem<demand 0.00 qs | v1 2.40 qs (max 70 MiB) | final 0.00 qs | series 0.00 qs
16G 6q +3GiB/3s (1 GiB/s)   base  0.00 qs            | v1 6.90 qs (max 94 MiB) | final 0.00 qs | series 0.00 qs
16G 6q +3GiB/1.5s (2 GiB/s) base  6.80 qs (696 MiB)  | v1 10.40 qs (1188 MiB)  | final 6.70 qs (680 MiB)
32G 8q +3GiB/1.5s (2 GiB/s) base  2.90 qs (711 MiB)  | v1 3.50 qs              | final 0.00 qs
8G 5q +1GiB/1s (8 seeds)    base  1.10 qs (39 MiB)   |                           final 1.70 qs (15 MiB)   <- the stated exception
```

The report's "9 of 10 cases, one overcommitted exception" is what I get. The #11121 replay is unchanged
by the bypass (17 rebalances, 29646 MiB = 29.0 GiB).

**New finding: the bypass is evaluated over all qubes on a number the qube controls.**
`postpone_balance()` (`systemstate.py:504-512`) returns "do not postpone" when any domain has
`dom.mem_used - used > 300 MiB`. `mem_used` is `int(meminfo) * 1024` with no upper bound
(`algo.py:37-44`). A qube's preferred memory is capped at its maxmem, so a qube that reports more and more
never changes its own target, but it keeps the condition true. Every honest qube's ordinary rebalance is
then applied at once. The baseline reset at each applied balance does not help: the attacker just adds
301 MiB again.

`adv_g_counter.py`: 16 GiB, dom0 + 4 honest qubes changing 30–80 MiB about once a second each, attacker
qube 9 (maxmem 1000 MiB) writes `memory/meminfo` 10×/s, 60 s, seed 1 (five more seeds in
`adv_g_counter-seeds.txt`):

```
base   none         applied balances 129 in 60 s | gross  31.4 GiB
base   counter      applied balances 130         | gross  31.3 GiB
final  none         applied balances  13         | gross  10.6 GiB | timer runs 12
final  counter      applied balances 126         | gross  31.5 GiB | attacker qube 9 target changes: 0
final  osc-only     applied balances  23         | gross  99.4 GiB      (attacker alternates 500 / 2500 MiB, no counter)
final  counter+osc  applied balances 217         | gross 784.3 GiB      (two qubes, or one after the other)
base   counter+osc  applied balances 222         | gross 734.9 GiB
means over seeds 2-6:  base none 132, base counter 131, final none 13, final counter 122;
                       counter+osc gross: base 754.0 GiB, final 786.7 GiB (+4 %)
```

Answers to the questions asked:

- *Can a malicious qube restore the churn at will?* Yes, completely, with one xenstore write per balance
  it wants to let through, and without using any memory.
- *Is that worse than today?* No. Applied balances stay at or just under today's count in every run. Gross
  movement was within 5 % of today's (the +4 % above is the worst I saw). It is the rate limit being
  switched off, nothing beyond.
- *Honest-looking variants* are bounded: a qube with maxmem 4000 MiB that really ramps 301 MiB per report
  and drops back gets 0.9 balances/s (today 4.1/s, `sawtooth` rows).

So the security bound in the report ("the result is at most today's behaviour") is right, and the sentence
before it is wrong: "a capped qube's reports do not change any target, so its requests stay
insignificant". Its own requests are insignificant; it is everybody else's requests it lets through.

**A fix that works in my test** (`results/clamp-experiment.diff`, not reviewed by anyone): count the growth
capped at the qube's maxmem, `min(dom.mem_used, dom.mem_max) - min(used, dom.mem_max)`.

```
clamp  counter      applied balances 13 | gross 10.5 GiB      (= no attacker)
clamp  counter+osc  applied balances 23 | gross 99.2 GiB      (= osc-only)
```

All 33 tests still pass, and the three growth cases I re-ran are identical to final
(`results/mystress-clamp.txt`). It needs its own unit test.

## 4. First-meminfo bypass. CONFIRMED

A domain without a baseline is new (`:507-512`); the baseline is rebuilt at every applied balance
(`:597-601`) and dropped in `del_domain()` (`:102`). A qube alternating invalid and valid meminfo gets one
forced balance, then needs an applied balance while its value is invalid before it can force the next:

```
base  toggle  applied balances 213-217 in 60 s       final toggle  applied balances 31-33 (0.5/s), timer runs 14-17
```

That is one forced plus one timer balance per window, as the report says, against 3.6/s today. The
implementer's "new qube in interval" stress case reproduces (expanded at its first report).

## 5. `qmemman-avail-mem`. CONFIRMED

`refresh_mem_actual()` before the final write (`:658-660`), a write on the abort path (`:646-647`), no
rewrite of an unchanged value (`:667-668`), write errors logged (`:676-678`). My round-1 reproducer:

```
v1:    after the applied balance ...: file  9376 MiB, true 10458 MiB, error -1082 MiB
final: after the applied balance ...: file 10458 MiB, true 10458 MiB, error +0 MiB
```

Round 1 only tested balloons that reach their target at once. With balloons that have not moved yet when
the file is written (`adv_i_avail_lag.py`):

```
[base]  lag=True  shutdown re-spread: file  8980 MiB | settled truth 13040 MiB | file error -4060 MiB
[final] lag=True  shutdown re-spread: file 13008 MiB | settled truth 13040 MiB | file error   -32 MiB
[final] lag=True  growth transfer  :  file 10362 MiB | settled truth 10334 MiB | file error   +28 MiB
```

About 30 MiB of rounding against 1.2–4 GiB before; the value does not depend on how far the balloons got,
as it should (a balance conserves total minus preferred). Two remarks, neither a defect: if the file is
deleted by something else it is recreated only when the value next changes (any meminfo change does
that); a permanently unwritable directory now logs a traceback per decision instead of failing the
decision.

## 6. `handle_request()` loop. CONFIRMED

`serve_requests()` (`:101-110`) calls `server.handle_request()` forever. With `server.timeout` and the
socket timeout both `None`, `handle_request()` blocks in `selector.select(None)` (Python 3.13.9
`socketserver` source read from the lab dom0). What `serve_forever()` does in addition is
`service_actions()`, a no-op for a plain `UnixStreamServer`, and the `shutdown()` handshake, which qmemmand
never uses. Exceptions leave both loops the same way. `adv_j_serve.py`, real handler, real socket:

```
serve_forever   idle wakeups in 5 s: 10 | responses ['OK','FAIL','OK',[b''],[],'INVALID_ARG','OK','OK'] | lock free: True
serve_requests  idle wakeups in 5 s:  0 | responses ['OK','FAIL','OK',[b''],[],'INVALID_ARG','OK','OK'] | lock free: True
```

(valid request, failed request, `set_mem`, non-ASCII bytes, connect-and-close, garbage, two requests on one
connection, next client.) The stock daemon in the lab shows the wakeups: one of its three threads went
from 11435 to 11455 voluntary context switches in 10 s, the other two did not move. The gain is 2 wakeups
per second of one dom0 thread, as claimed and no more. The new test reads `/proc/self/task/<tid>/status`;
it passed 8 of 8 runs and alone.

## 7. Series and stacking. CONFIRMED-WITH-CORRECTIONS

```
git am main OK        am-tree=1ba6aa64... branch-tree=1ba6aa64...   (each of the 4 intermediate trees equal too)
git am release4.3 OK  am-tree=d3cca188... branch-tree=d3cca188...
[main]       1: 21 failed, 12 passed -> 33 passed     2: 1 failed (test_020_unchanged_target_not_rewritten) -> 34 passed
             3: 1 failed (test_030_static_max_read_only_without_hotplug_max) -> 35      4: 1 failed (test_000_idle_request_server_does_not_wake_up) -> 36
[release4.3] the same four lines
```

The code part of every commit is identical on main and release4.3. The five fixups equal the files in
`round2-fixups/` and autosquash to the tree of `485de597` (`329a7628…`). Stat of the fix: 3 files,
+904/−21, 719 lines of tests, as stated. 0001 in the run directory and `series-main/0001` differ only in
the mail header. No open upstream PR touches these functions (5 open PRs mention qmemman; #783 is a debug
log switch). #11121 is still open, "needs diagnosis", last updated 2026-11-24.

**Correction 7a — commit 2 can skip a new qube's first `mem_set()` (low, no impact demonstrated).**
`add_domain()` sets `last_target` from the `memory/target` libxl wrote. If the first target qmemman
computes equals it byte for byte, `if mem == dom.last_target: continue` (`:652-655`) skips the call that
would also have set the qube's Xen limit (`domain_setmaxmem(target + 1 MiB)`, `:216-218`).
`adv_k_misc.py`, a qube with memory = maxmem = 1000 MiB that reports meminfo:

```
[base]   K1 domain_setmaxmem calls for the new qube 7: 1
[final]  K1 domain_setmaxmem calls for the new qube 7: 1
[series] K1 domain_setmaxmem calls for the new qube 7: 0
```

In this case libxl's limit already equals the target, so nothing changes in effect, and I could not
construct a case where the two differ (an uncapped qube's computed target is not byte-equal to its initial
memory). I flag it because the Xen limit is what stops a qube that ignores its balloon target, and
"qmemman has set the limit at least once" is a property worth keeping exact: skip only when qmemman has
already called `mem_set()` for that domain. Xen 4.19 accepts a limit below the current allocation
(`domctl.c:851-856`), so there is no failed-call-never-retried problem.

Other remarks: commits are not GPG-signed (stated in the report; upstream requires signed commits).
Commit 3 is behaviour-neutral (`static_max` is only read in the `elif`).

## 8. Numbers. CONFIRMED as stated tiers

Re-run on variants I rebuilt from git: #11121 base 337 rebalances / 2696 writes / 183373 MiB (179.1 GiB) /
lock 82 % / wait 112, 354, 602 ms; final 17 / 135 / 29646 MiB (29.0 GiB) / 13 % / 36, 335, 799 ms / 6
stuck / 16 timer runs; series 76 writes, 0 unchanged. Percentages check (−95 %, −95 %, −84 %). User's
machine model: 184 → 25 and 294 → 59 busy-qube writes. The round-1 caveats stand and the report now states
them: open-loop replay of an undiagnosed issue, nothing validates the simulator for the patched daemon,
live lab run was round-1 code in the all-at-maxmem regime only.

One real-hardware sample of today's behaviour, for scale only: in my own qube on the user's machine
(`disp4869`, stock qmemman) `timeout 40 xenstore-watch memory/target | wc -l` gave 11, so about 10 target
writes in 40 s while this session was running.

## 9. Security. CONFIRMED-WITH-CORRECTIONS

- Invariant 1: still only `memory/meminfo` through the unchanged digits-only parser. The new
  `has_unknown_domains()` reads Xen's domain list, which is dom0 data. No new key, watch, grant or
  privilege. The timer never touches the watcher's xenstore handle.
- Invariant 2: scrubbing untouched. Cross-qube signal: slower for surplus changes, unchanged for urgent
  ones (round-1 nuances stand). Item 3 adds one fact: a qube can restore today's signal rate at will, so
  the patch must not be described as reducing that channel against a hostile qube.
- "No qube can force more than today": true as an upper bound in every run I made, false as "a qube cannot
  defeat the rate limit" (item 3).
- Commit 2 changes when qmemman sets a qube's Xen memory limit (item 7a); no weakening shown.
- Commit 4 does not change what the request handler accepts or validates (item 6).

**Side observation, existing upstream code, not caused by the patch** (`adv_k_misc.py`, same result on
base, final and series; real `algo.py`/`systemstate.py`/`qmemmand.py`, fake Xen; **not tested live**, no
impact beyond these lines is claimed):

```
[base] K2 after qube 9 wrote a 400-digit meminfo: do_balance() raises OverflowError: int too large to convert to float
       | target writes after qube 1 then grew 600 -> 3000 MiB: 0 | request_mem(12 GiB) response: [] | lock free: True
[base] K2 after qube 9 wrote a normal value again: target writes 4
```

`pref_mem()` multiplies the unbounded integer by 1.3 (`algo.py:56`). While one qube's meminfo holds such a
number, every `do_balance()` raises, and a `request_mem` that needs ballooning gets no answer. I found no
upstream issue for it (0 search hits). It recovers when the qube writes a normal value or stops. Bounding
the parsed value (for example at the qube's maxmem) would close both this and item 3. Whether to test it
live is the coordinator's call; I did not, because it would stop memory balancing for every session in
the shared lab.

## What should change before this goes upstream

1. **Growth bypass:** cap the compared values at the qube's maxmem (or bound the parsed meminfo), add a
   test with a qube that only counts up, and correct §6 of the report and the commit message accordingly.
2. Move `has_unknown_domains()` inside the `try` in `deferred_balance()`; consider a retry cap for the
   wait.
3. Commit 2: do not skip a domain's first `mem_set()`.
4. Sign the commits.
5. Run the real-hardware plan below and report its numbers as the only performance claim.

## Real-hardware test plan (the remaining condition)

Machine: real Qubes OS 4.3, 16–32 GiB, at least 6 running qubes with memory balancing, stock packages
left installed. Run the patched daemon from an overlay directory exactly as in the lab procedure
(`PYTHONPATH` overlay with only `qmemman/systemstate.py` and `tools/qmemmand.py` replaced, a trap and a
detached fail-safe that restart `qubes-qmemman`). Order stock → patched → stock, 10 minutes each, same
scripted workload.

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
| 8 | throwaway qube writes a rising number to `memory/meminfo` 10×/s | before fix 1: rate equals stock; after fix 1: rate equals scenario 1 |
| 9 | suspend and resume; `systemctl restart qubes-qmemman` | balancing continues, no leftover timer, no traceback |
| 10 | 24 h of normal use with the debug log on | no traceback, no "Xen free … below acceptable value", timer runs ≤ 1 per 5 s |

## Not verified

- Anything live for the round-2 code. All round-2 behaviour is UNIT / THREAD / MODEL.
- Real balloon speed, real urgent-path latency, and whether ballooning feeds back into reported usage on
  the #11121 machine (unchanged from round 1).
- `mypy`; the CI's pinned `black`/`pylint` versions.
- Whether a persistent "unknown, not dying" Xen domain can occur in normal operation (item 1a).
- The direct Gemini review of round 2 is a separate task; this file covers only the Fable review.
