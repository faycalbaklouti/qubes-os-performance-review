# Fork server before autostart: bare-metal A/B on Qubes OS 4.3.2

Change tested: `qubes-gui-agent-linux` patch "Start qrexec fork server before processing autostart entries"
(`build/applied.patch`), on qubes-gui-agent 4.3.21. Run 2026-12-10, 16:59-17:28 UTC, run id `20261210T165914Z`.
Evidence tier: REAL HW A/B (installed system), bare metal, rented server.

## Result

The patch does what it says inside the qube, but on this machine the first app window does not appear any sooner.
In all 30 patched runs the qrexec fork server started at the moment the qube's graphical session was ready
(within 0.007 s). In the 30 stock runs it started 0.22-0.31 s later. Inside fresh AppVMs, `qubes.WaitForSession`
returned 0.26 s sooner after session ready (median of 10 pairs, sooner in 10/10). In dom0, `qvm-run` returned
0.22 s sooner (sooner in 10/10); it returns once `qubes.WaitForSession` is done and the app request is handed over.

The window did not follow. Patched minus stock, the median paired difference in time to the first window was
-0.018 s for a fresh AppVM, -0.036 s for a preloaded disposable and +0.027 s for a fresh disposable (10 pairs each).
The 95 % confidence intervals of the mean paired difference are -0.074..+0.034 s, -0.121..-0.011 s and
-0.160..+0.131 s. So a gain larger than about 0.07, 0.12 or 0.16 s is ruled out in the three cases, well short
of the 0.5 s the change was expected to give and of the test plan's 0.20 s threshold.

The AppVM and fresh-disposable pairs go both ways. The preload pairs lean toward the patch (faster in 8/10, and
the interval excludes zero), but most of that lean arises before the patched code runs. Between the request and
session ready both arms run the same code, and that part holds 0.039 s of the mean 0.066 s difference. Round 1's
-0.220 s came entirely from it (-0.241 s before session ready, +0.021 s after). From session ready to the window
the preload difference is -0.041 s (median, patched lower in 6/10; 95 % interval of the mean -0.070..+0.016 s).
These splits join the dom0 and qube clocks at the unpause (see the next section).

In every patched run the app started while autostart was still running (30/30; stock 0/30). In fresh AppVMs,
where both ends are timed in dom0, the wait from `qvm-run` returning to the window grew by 0.233 s, about what
the earlier return had saved. Preloaded disposables did not get slower, and qube start time did not change.

All 20 preload runs showed the 4.3 case, in both arms. The preload was paused before its graphical session
started: the session target, autostart and the fork server were all reached only after the unpause at first use.

By the test plan's own rule (TEST-PLAN.md section 4) there is no 4.3 performance claim to make, because V1
(first app sooner in a fresh AppVM) is INCONCLUSIVE.

## First window: what a user would notice

Seconds on the dom0 clock, 10 runs per arm in every row. "Patched minus stock" is the median of the 10 per-round
paired differences, with their min..max. "Patched lower" counts pairs where the patched run was faster.

| Case | Timed from, to | Stock median (min-max) | Patched median (min-max) | Patched minus stock | Patched lower |
|---|---|---|---|---|---|
| Fresh AppVM | `qvm-run` to window | 1.836 (1.745-1.896) | 1.800 (1.734-1.931) | -0.018 (-0.130..+0.123) | 6/10 |
| Preloaded disposable | request to window | 1.751 (1.675-2.284) | 1.693 (1.628-2.064) | -0.036 (-0.220..+0.030) | 8/10 |
| Fresh disposable | request to window | 8.453 (8.332-8.909) | 8.532 (8.237-8.698) | +0.027 (-0.456..+0.264) | 4/10 |
| Fresh AppVM | `qvm-start` duration | 6.493 (6.300-6.861) | 6.586 (6.288-6.740) | -0.058 (-0.294..+0.407) | 5/10 |
| Fresh AppVM | `qvm-start` to window | 8.373 (8.055-8.730) | 8.350 (8.023-8.671) | -0.065 (-0.300..+0.530) | 6/10 |
| Preloaded disposable | request to next preload ready | 12.183 (12.133-13.145) | 12.145 (12.046-12.560) | -0.066 (-0.584..+0.037) | 7/10 |

Round 1 of the preload case is the slowest pair in both arms (2.284 and 2.064 s). Its preloads had been sitting
paused since setup, about 400 s instead of about 30 s.

## Inside the qube: where the saved time goes

"Session ready" is the journal entry for reaching `qubes-graphical-session.target`. Seconds on the qube's uptime
clock, median (min-max), 10 runs per cell.

| Step | AppVM stock | AppVM patched | Preload stock | Preload patched | Fresh disp. stock | Fresh disp. patched |
|---|---|---|---|---|---|---|
| Session ready to fork server started | 0.253 (0.237-0.291) | -0.002 (-0.007-0.003) | 0.256 (0.223-0.307) | -0.002 (-0.005-0.002) | 0.254 (0.241-0.273) | -0.001 (-0.004-0.006) |
| Session ready to app command runs | 0.601 (0.581-0.637) | 0.307 (0.253-0.403) | 0.550 (0.467-0.586) | 0.268 (0.239-0.347) | 0.588 (0.549-0.621) | 0.255 (0.221-0.409) |
| Autostart still running when the app started | 0/10 | 10/10 | 0/10 | 10/10 | 0/10 | 10/10 |
| Autostart run time | 0.435 (0.380-0.470) | 0.480 (0.450-0.520) | 0.405 (0.340-0.450) | 0.490 (0.440-0.560) | 0.395 (0.360-0.470) | 0.465 (0.430-0.500) |

Fork-server start times come from `/proc`, which counts in 0.01 s steps, so the patched values near zero mean
"at the session target". The fresh-AppVM runs also time this from dom0:

| Fresh AppVM, dom0 clock | Stock | Patched | Patched minus stock | Patched lower |
|---|---|---|---|---|
| `qvm-run` start to `qvm-run` returned (`qubes.WaitForSession` done and the app request handed over) | 1.429 (1.308-1.537) | 1.129 (1.095-1.338) | -0.220 (-0.409..-0.125) | 10/10 |
| `qvm-run` returned to window | 0.406 (0.333-0.502) | 0.628 (0.591-0.769) | +0.233 (+0.094..+0.338) | 0/10 |

Inside the AppVM, `qubes.WaitForSession` returned 0.311 s (0.267-0.356) after session ready on stock and
0.057 s (0.015-0.093) with the patch, 0.261 s sooner in the median pair (0.184-0.336, sooner in 10/10).

Measured from session ready, where the patch first acts, neither window difference can be told apart from zero.
These figures join the dom0 and qube clocks at an event both sides log, so they are derived estimates. For the
AppVM the join is dom0's `qvm-run` start and the qube's start of `qubes.WaitForSession`. For the preload it is
dom0's unpause event and the qube's first log line after the pause.

| Session ready to window, patched minus stock (10 pairs) | Median (min..max) | Patched lower | 95 % interval of the mean |
|---|---|---|---|
| Fresh AppVM | -0.020 (-0.095..+0.064) | 8/10 | -0.057..+0.008 |
| Preloaded disposable | -0.041 (-0.113..+0.062) | 6/10 | -0.070..+0.016 |

So the app command runs 0.29-0.34 s sooner after session ready (median paired differences in the three cases),
yet the window time stays where it was; in the AppVM case the window took 0.233 s longer after `qvm-run`
returned. The app now starts up next to the autostart entries. That it loses the time to CPU sharing on the
qube's 2 vCPUs is a guess: it fits autostart itself taking 0.05-0.09 s longer in the patched arm (paired
medians; longer in 29 of 30 pairs, 1 tie), but waiting for the X server, the session bus or the disk would look
the same in these data. This run does not show the cause. It did not try more vCPUs, a different app, or an app
started after autostart ends.

The disposable runs logged no separate `qubes.WaitForSession` call (`qvm-run --dispvm` makes none), so that step
is timed only for AppVMs.

## Preloaded disposables: which case the runs show

| Preload runs | Stock | Patched |
|---|---|---|
| A preloaded disposable was used | 10/10 | 10/10 |
| Session ready before the preload was paused | 0/10 | 0/10 |
| Fork server started before the pause | 0/10 | 0/10 |
| Request to unpause (dom0 events), s | 0.072 (0.071-0.110) | 0.072 (0.071-0.081) |
| Time spent paused, s (rounds 2-10) | 29.59 (29.50-30.99), n=9 | 29.56 (29.19-30.31), n=9 |
| Unpause to autostart done (guest), s | 1.339 (1.216-1.920) | 1.399 (1.275-1.839) |

On 4.3.2 the whole graphical session of a preload starts at first use in both arms, as the kit's source check
expected (dom0 pauses a preload after `qubes.WaitForRunningSystem` and starts no GUI daemon for it until use).
So here the patch moves no extra autostart work into first use: after the unpause, autostart finished 0.061 s
later in the patched arm (median of 10 pairs, -0.080..+0.230, patched sooner in 1/10). Round 1's paused time is
missing because those preloads were paused during setup, before the event log started.

The review's concern (dom0 pausing a preload as soon as `qubes.WaitForSession` returns, so that autostart moves
into first use) needs `main`/Qubes 4.4 (core-admin 83769864 with gui-agent 61f1606). This run says nothing about it.

## Kit verdicts

From `results/20261210T165914Z/REPORT.md` (the kit's `analysis/analyze.py`, thresholds in TEST-PLAN.md section 4):

| Check | Verdict | Detail |
|---|---|---|
| V1 fresh AppVM, first app sooner | INCONCLUSIVE | median -0.018 s, patched faster in 6/10 pairs |
| V2 preloaded disposable, first use not slower | PASS (no regression) | median -0.036 s, patched slower in 2/10 pairs |
| V3 qube start unchanged | PASS | median -0.058 s over 10 pairs |
| V4 fresh disposable, first app sooner | FAIL (no gain shown; not a regression) | median +0.027 s, patched faster in 4/10 pairs |
| M1 fork server right after session ready, only when patched | PASS | stock median 0.254 s; patched at most 0.10 s in 20/20 AppVM and fresh-disposable runs |
| M4 no fork server ignores SIGINT or SIGQUIT | PASS | 0 of 60 runs |

## Method

| Item | Value |
|---|---|
| Machine | OVH RISE-1 rented server: Intel Xeon E-2386G (6 cores; Xen `smt=off`, 6 CPUs; `hwp`, turbo on), 32 GiB, NVMe, ASPEED BMC VGA, no real GPU |
| dom0 | Qubes OS R4.3.2: Xen 4.19.6-7, kernel 6.18.64-1, qubes-core-dom0 4.3.53, core-admin-client 4.3.36, gui-daemon 4.3.20, qrexec-dom0 4.3.15. `dnf5 check-upgrade` with current + security-testing at 17:27 UTC: nothing newer (rc 0) |
| Template | fedora-44-xfce: qubes-gui-agent 4.3.21-1.fc44, core-agent 4.3.48-1.fc44, core-qrexec 4.3.15-1.fc44 (read back in all 60 runs). The R4.3 fc44 repos had nothing newer at 17:00 UTC (current, current-testing, security-testing) |
| Arms | Two clones of fedora-44-xfce. Stock keeps the shipped files. Patched replaces exactly two files, checked by sha256 in every run: `/usr/bin/qubes-session` (4d618694... to c5714b0a...) and `/etc/xdg/autostart/qubes-qrexec-fork-server.desktop` (8a815a54... to ba54109a...). Both arms get the same trace wrappers and the same probe app, `xfce4-terminal --disable-server` |
| Test qubes | No network, 2 vCPUs, 400 MB initial and 4000 MB max memory. Each was booted once and opened the probe once before measuring |
| Runs | 3 cases x 10 rounds x 2 arms = 60 runs, stock then patched in every round (`ORDER=ABAB`). First request 17:01:25 UTC, last request 17:22:49, last window 17:22:58. All 60 runs are valid |
| Before each run | 3 s settle, then the host had to be at most 10 % busy over two 1 s windows (from `xl list` CPU time). Busy before runs: median 1.6-3.2 %, max 3.2 %; no idle-wait timeouts |
| dom0 timing | bash `$EPOCHREALTIME`, and the X `MapNotify` of the probe window on dom0's X server. All 60 mapped windows were the probe (title `perf2fork-probe`, a managed window) |
| Guest timing | The qube's journal, `/proc` and the trace wrappers, on the qube's uptime clock |
| Commands | `kit/00-preflight.sh` (PREFLIGHT: OK), `RUN_ID=20261210T165914Z kit/run-all.sh` (setup, measurement, collect), `kit/90-restore.sh --purge`. `kit/config.env` differs from the example only in `DOM0` and `SSH_OPTS` (key and known_hosts from HOST.md) |

dom0 screen saver: when the test started, xfce4-screensaver had been active since 16:48 (screen blanked, not locked).
It was turned off for setup and the whole measurement (`xset s off -dpms`, `xfce4-screensaver-command
--deactivate`, then `--poke` every 30 s), and put back as found afterwards. The root window read back 1 colour
before (16:58), 27 colours with the saver off (16:58) and again after the last run (17:26), and 1 colour after
the restore (17:27). The saver reported "inactive" at every 5-minute check from 16:58 to 17:23. The window
timing itself uses X map events, not screen pixels.

## Two kit fixes made after the run

Both are analysis-side defects that only real Qubes could show. The measurement was not repeated, and no raw
file changed. The diff is `bm-run/KIT-CHANGES.diff` and the original files are in `bm-run/kit-orig/`. The first
report and its inputs are kept as `results/20261210T165914Z/orig-*`; it excluded 40 of 60 runs.

1. `analysis/analyze.py` excluded all 40 disposable runs (both arms) as "2 fork servers". In a disposable,
   `qvm-run --dispvm` waits for the app, so the fork server's per-request child is still alive when the kit
   collects. In every one of those runs the second process was a child of the server, started 0.01-0.12 s after
   it and 0.10-0.33 s before the app command ran. The fix counts only processes whose parent is not a fork
   server, and it still checks the signal mask of every fork-server process. Result: exactly one server in all 60 runs, plus one
   child in each of the 40 disposable runs and none in the AppVM runs.
2. `kit/dom0/p2f-emit.py` reported negative pause times for preloads (paused -5.6 s, unpaused 35 s before the
   request). qubesd sends `domain-unpaused` once when it creates the preload, before pausing it, and the emitter
   took that first event. The fix pairs the last pause before the request with the first unpause after it. The
   60 records were re-made from the unchanged raw files. Only those two fields changed, in the 20 preload
   records (`bm-run/raw/12-reemit-compare.txt`).

TEST-PLAN.md section 1 also had a wrong commit id: the late GUI daemon for preloads in `qvm-start-daemon` is
core-admin-client 9c32984; 212b148e is the core-admin commit with the same subject. That line now names both.

## Other observations

The stock fork server started 0.254 s after session ready (median of 30 runs, 0.223-0.307). The earlier review
measured 0.50 s once, on other hardware.

No fork server ignored SIGINT or SIGQUIT (60/60 runs). The arms differ in one other signal the fork server
ignores, SIGXFSZ. The stock server ignores it in all 30 runs (`SigIgn` 0x1011000) and the patched one does not
(0x11000, 30/30). The per-request children seen in the 40 disposable runs split the same way (0x1001000 stock,
0x1000 patched, 20/20 each). The stock server is started by the autostart program `qubes-session-autostart`, the
patched one by the session script `qubes-session`. No run recorded the signal mask of an app started through the
fork server, so whether apps see this difference is not shown here.

## What this shows and what it does not

It shows, for this machine and these versions, with fresh `fedora-44-xfce` qubes and disposables without network:

- the patch starts the fork server at session ready instead of about 0.25 s later, and `qvm-run` returns
  about 0.22 s sooner in AppVMs;
- the first window of a fresh AppVM, a preloaded disposable or a fresh disposable is not meaningfully sooner:
  median paired changes of -0.018, -0.036 and +0.027 s, and a gain larger than about 0.07, 0.12 or 0.16 s is
  ruled out (95 % intervals). Most of the preload lean arises before the patched code runs;
- first use of a preloaded disposable is not slower, the refill time does not change, and qube start time does not change;
- on 4.3.2 a preload's whole graphical session starts at first use in both arms (20/20 runs).

It does not show:

- anything about `main`/Qubes 4.4, where dom0 waits for the session before pausing a preload. The review's
  preload concern is still unmeasured;
- why the window is not sooner (CPU sharing with autostart is a guess, not tested);
- changes smaller than about 0.05 s for a fresh AppVM or a preloaded disposable, or about 0.15 s for a fresh
  disposable, whose pairs vary more: those are the 95 % margins of the mean of 10 pairs. The test was built to
  see the expected ~0.5 s;
- other hardware: this is a 6-core 3.5 GHz server CPU with NVMe storage and dom0's X on a BMC VGA, not a laptop
  or desktop with a GPU or a slower disk;
- when the window's content is drawn: the end point is the X map event of the window-manager frame in dom0;
- other templates (Debian, Whonix, minimal), qubes with a netvm, a GuiVM, users with extra autostart entries,
  heavier apps than `xfce4-terminal`, or a busy host;
- exact absolute times: every timed step includes the trace wrappers (a few ms) and, in dom0, starting the GUI daemon;
- anything about security beyond the fork-server count and the signal masks above.

## Restore

`kit/90-restore.sh --purge` removed the 8 test qubes and the 2 remaining preloads, printed `RESTORE: OK (all p2f-*
qubes removed, fedora-44-xfce unchanged)`, copied dom0's `/root/perf2fork` here and deleted it. The screen saver
was put back as found. The proof is `RESTORE-PROOF.md`: only dom0 running, the same three qubes and the same LV
names as before the test, fedora-44-xfce prefs, features and root volume info identical to the preflight snapshot
and never started, `rpm -V` unchanged, same qmemmand and X session processes, dom0 up to date.

## Files

| Path (under `forkserver/`) | What it is |
|---|---|
| `results/20261210T165914Z/REPORT.md` | Kit report with the fixed analysis (`runs.csv`, `summary.json` beside it) |
| `results/20261210T165914Z/runs.jsonl` | The 60 run records, re-made with the fixed emitter |
| `results/20261210T165914Z/raw/<case>-<arm>-<round>/` | Per-run raw data: `meta.env`, `xwatch.jsonl`, `guest.json` (trace, journal stamps, fork servers, file hashes), preload JSON |
| `results/20261210T165914Z/events.jsonl` | qubesd events during the measurement |
| `results/20261210T165914Z/orig-*` | The first analysis, before the kit fixes |
| `results/setup/`, `results/preflight-*.txt`, `results/restore-*.txt`, `results/src-template-*` | Setup logs and manifests, preflight, restore, template snapshot |
| `results/results/20261210T165914Z/` | The copy of dom0's run directory made by `90-restore.sh --purge`. Its `raw/` and `events.jsonl` are byte-identical to the ones above; its `runs.jsonl` holds the records as first emitted in dom0 (identical to `orig-runs.jsonl`) |
| `bm-run/tables-per-run.md` | Every run, one row each (made by `bm-run/extra-tables.py`) |
| `bm-run/run-all.console.log` | Console of the whole kit run |
| `bm-run/raw/` | Every test script run in dom0 with its output: host state before, screen saver, restore proof |
| `bm-run/KIT-CHANGES.diff`, `bm-run/kit-orig/` | The two kit fixes and the TEST-PLAN.md commit-id correction |

<details><summary>Every run (from bm-run/tables-per-run.md)</summary>

### appvm: every run (A = stock, B = patched; times in s; dom0 clock)

| round | arm | app_s | qvmrun_s | start_s | total_s | socket_after_target_s | probe_after_target_s | autostart_s | autostart_running_at_probe | busy % | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A | 1.877 | 1.519 | 6.431 | 8.308 | 0.271 | 0.581 | 0.460 | no | 3.2 | yes |
| 1 | B | 1.792 | 1.201 | 6.685 | 8.477 | -0.001 | 0.349 | 0.480 | yes | 1.6 | yes |
| 2 | A | 1.745 | 1.308 | 6.310 | 8.055 | 0.266 | 0.626 | 0.470 | no | 3.2 | yes |
| 2 | B | 1.868 | 1.100 | 6.717 | 8.585 | -0.003 | 0.257 | 0.470 | yes | 3.2 | yes |
| 3 | A | 1.766 | 1.350 | 6.300 | 8.066 | 0.246 | 0.596 | 0.440 | no | 3.2 | yes |
| 3 | B | 1.761 | 1.141 | 6.555 | 8.316 | -0.004 | 0.306 | 0.480 | yes | 3.2 | yes |
| 4 | A | 1.896 | 1.518 | 6.527 | 8.422 | 0.241 | 0.601 | 0.380 | no | 3.2 | yes |
| 4 | B | 1.825 | 1.109 | 6.629 | 8.454 | -0.005 | 0.265 | 0.450 | yes | 3.2 | yes |
| 5 | A | 1.756 | 1.337 | 6.797 | 8.553 | 0.246 | 0.636 | 0.430 | no | 1.6 | yes |
| 5 | B | 1.766 | 1.114 | 6.618 | 8.384 | -0.002 | 0.268 | 0.510 | yes | 3.2 | yes |
| 6 | A | 1.829 | 1.435 | 6.448 | 8.277 | 0.270 | 0.600 | 0.410 | no | 3.2 | yes |
| 6 | B | 1.753 | 1.118 | 6.452 | 8.205 | 0.003 | 0.253 | 0.470 | yes | 3.2 | yes |
| 7 | A | 1.864 | 1.425 | 6.459 | 8.323 | 0.250 | 0.620 | 0.430 | no | 3.2 | yes |
| 7 | B | 1.734 | 1.095 | 6.288 | 8.023 | -0.007 | 0.343 | 0.520 | yes | 3.2 | yes |
| 8 | A | 1.842 | 1.340 | 6.657 | 8.499 | 0.237 | 0.637 | 0.440 | no | 3.2 | yes |
| 8 | B | 1.812 | 1.215 | 6.460 | 8.272 | 0.003 | 0.353 | 0.460 | yes | 3.2 | yes |
| 9 | A | 1.802 | 1.432 | 6.717 | 8.519 | 0.291 | 0.601 | 0.450 | no | 1.6 | yes |
| 9 | B | 1.808 | 1.214 | 6.423 | 8.231 | -0.002 | 0.308 | 0.490 | yes | 3.2 | yes |
| 10 | A | 1.869 | 1.537 | 6.861 | 8.730 | 0.256 | 0.596 | 0.380 | no | 3.2 | yes |
| 10 | B | 1.931 | 1.338 | 6.740 | 8.671 | 0.003 | 0.403 | 0.490 | yes | 3.2 | yes |

Guest timeline, median (min-max, n) of valid runs, seconds on the qube uptime clock:

| step | A (stock) | B (patched) |
|---|---|---|
| session target -> fork server process started | 0.253 (0.237-0.291, n=10) | -0.002 (-0.007-0.003, n=10) |
| session target -> first qubes.WaitForSession returned | 0.311 (0.267-0.356, n=10) | 0.057 (0.015-0.093, n=10) |
| session target -> probe command runs | 0.601 (0.581-0.637, n=10) | 0.307 (0.253-0.403, n=10) |
| qubes-session-autostart run time | 0.435 (0.380-0.470, n=10) | 0.480 (0.450-0.520, n=10) |

### preload: every run (A = stock, B = patched; times in s; dom0 clock)

| round | arm | first_use_s | refill_s | paused_s | unpause_after_req_s | socket_after_target_s | probe_after_target_s | autostart_s | session_before_pause | forkserver_before_pause | pause_gap_s | autostart_running_at_probe | busy % | valid |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | A | 2.284 | 13.145 | - | 0.083 | 0.307 | 0.467 | 0.390 | no | no | 394.108 | no | 3.2 | yes |
| 1 | B | 2.064 | 12.560 | - | 0.073 | -0.003 | 0.347 | 0.530 | no | no | 414.343 | yes | 1.6 | yes |
| 2 | A | 1.749 | 12.201 | 30.986 | 0.110 | 0.291 | 0.541 | 0.410 | no | no | 31.139 | no | 3.2 | yes |
| 2 | B | 1.725 | 12.122 | 30.315 | 0.072 | 0.002 | 0.272 | 0.520 | no | no | 30.466 | yes | 3.2 | yes |
| 3 | A | 1.788 | 12.257 | 29.601 | 0.072 | 0.261 | 0.571 | 0.420 | no | no | 29.641 | no | 1.6 | yes |
| 3 | B | 1.672 | 12.155 | 29.574 | 0.072 | -0.005 | 0.265 | 0.490 | no | no | 29.629 | yes | 3.2 | yes |
| 4 | A | 1.783 | 12.209 | 29.589 | 0.072 | 0.250 | 0.550 | 0.390 | no | no | 29.634 | no | 1.6 | yes |
| 4 | B | 1.738 | 12.191 | 29.436 | 0.072 | 0.000 | 0.290 | 0.510 | no | no | 29.494 | yes | 3.2 | yes |
| 5 | A | 1.689 | 12.138 | 29.588 | 0.072 | 0.223 | 0.523 | 0.340 | no | no | 29.644 | no | 3.2 | yes |
| 5 | B | 1.661 | 12.085 | 29.557 | 0.071 | -0.003 | 0.267 | 0.450 | no | no | 29.633 | yes | 3.2 | yes |
| 6 | A | 1.743 | 12.155 | 29.720 | 0.071 | 0.251 | 0.541 | 0.410 | no | no | 29.872 | no | 3.2 | yes |
| 6 | B | 1.773 | 12.191 | 29.670 | 0.071 | -0.001 | 0.239 | 0.470 | no | no | 29.828 | yes | 1.6 | yes |
| 7 | A | 1.713 | 12.133 | 29.625 | 0.074 | 0.280 | 0.550 | 0.400 | no | no | 29.676 | no | 3.2 | yes |
| 7 | B | 1.713 | 12.136 | 29.496 | 0.071 | -0.003 | 0.247 | 0.560 | no | no | 29.539 | yes | 1.6 | yes |
| 8 | A | 1.753 | 12.166 | 29.499 | 0.072 | 0.236 | 0.566 | 0.380 | no | no | 29.558 | no | 3.2 | yes |
| 8 | B | 1.628 | 12.046 | 29.485 | 0.072 | -0.002 | 0.278 | 0.440 | no | no | 29.654 | yes | 3.2 | yes |
| 9 | A | 1.779 | 12.210 | 29.547 | 0.072 | 0.246 | 0.586 | 0.450 | no | no | 29.591 | no | 3.2 | yes |
| 9 | B | 1.660 | 12.095 | 29.780 | 0.072 | -0.002 | 0.258 | 0.480 | no | no | 29.841 | yes | 3.2 | yes |
| 10 | A | 1.675 | 12.165 | 29.541 | 0.072 | 0.262 | 0.562 | 0.420 | no | no | 29.630 | no | 3.2 | yes |
| 10 | B | 1.662 | 12.185 | 29.187 | 0.081 | 0.000 | 0.270 | 0.490 | no | no | 29.274 | yes | 1.6 | yes |

Guest timeline, median (min-max, n) of valid runs, seconds on the qube uptime clock:

| step | A (stock) | B (patched) |
|---|---|---|
| session target -> fork server process started | 0.256 (0.223-0.307, n=10) | -0.002 (-0.005-0.002, n=10) |
| session target -> first qubes.WaitForSession returned | - | - |
| session target -> probe command runs | 0.550 (0.467-0.586, n=10) | 0.268 (0.239-0.347, n=10) |
| qubes-session-autostart run time | 0.405 (0.340-0.450, n=10) | 0.490 (0.440-0.560, n=10) |

### cold: every run (A = stock, B = patched; times in s; dom0 clock)

| round | arm | first_use_s | socket_after_target_s | probe_after_target_s | autostart_s | autostart_running_at_probe | busy % | valid |
|---|---|---|---|---|---|---|---|---|
| 1 | A | 8.434 | 0.245 | 0.565 | 0.360 | no | 3.2 | yes |
| 1 | B | 8.698 | 0.001 | 0.221 | 0.430 | yes | 3.2 | yes |
| 2 | A | 8.435 | 0.250 | 0.590 | 0.370 | no | 1.6 | yes |
| 2 | B | 8.372 | 0.000 | 0.250 | 0.440 | yes | 3.2 | yes |
| 3 | A | 8.464 | 0.259 | 0.549 | 0.430 | no | 1.6 | yes |
| 3 | B | 8.542 | -0.002 | 0.298 | 0.500 | yes | 1.6 | yes |
| 4 | A | 8.429 | 0.241 | 0.621 | 0.420 | no | 1.6 | yes |
| 4 | B | 8.237 | -0.002 | 0.238 | 0.450 | yes | 1.6 | yes |
| 5 | A | 8.909 | 0.255 | 0.595 | 0.410 | no | 1.6 | yes |
| 5 | B | 8.453 | -0.001 | 0.409 | 0.480 | yes | 1.6 | yes |
| 6 | A | 8.442 | 0.246 | 0.586 | 0.390 | no | 1.6 | yes |
| 6 | B | 8.631 | -0.001 | 0.259 | 0.460 | yes | 1.6 | yes |
| 7 | A | 8.565 | 0.273 | 0.583 | 0.370 | no | 1.6 | yes |
| 7 | B | 8.582 | 0.006 | 0.316 | 0.480 | yes | 1.6 | yes |
| 8 | A | 8.580 | 0.255 | 0.615 | 0.400 | no | 1.6 | yes |
| 8 | B | 8.647 | 0.000 | 0.270 | 0.470 | yes | 1.6 | yes |
| 9 | A | 8.608 | 0.273 | 0.593 | 0.470 | no | 1.6 | yes |
| 9 | B | 8.523 | -0.004 | 0.246 | 0.480 | yes | 1.6 | yes |
| 10 | A | 8.332 | 0.253 | 0.583 | 0.390 | no | 1.6 | yes |
| 10 | B | 8.368 | -0.002 | 0.238 | 0.450 | yes | 1.6 | yes |

Guest timeline, median (min-max, n) of valid runs, seconds on the qube uptime clock:

| step | A (stock) | B (patched) |
|---|---|---|
| session target -> fork server process started | 0.254 (0.241-0.273, n=10) | -0.001 (-0.004-0.006, n=10) |
| session target -> first qubes.WaitForSession returned | - | - |
| session target -> probe command runs | 0.588 (0.549-0.621, n=10) | 0.255 (0.221-0.409, n=10) |
| qubes-session-autostart run time | 0.395 (0.360-0.470, n=10) | 0.465 (0.430-0.500, n=10) |

</details>

