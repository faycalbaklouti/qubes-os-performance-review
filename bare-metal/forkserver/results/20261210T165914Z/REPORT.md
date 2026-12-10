# perf2fork A/B report

Records: 60 (valid 60, excluded 0). Run ids: 20261210T165914Z. Hosts: dom0.
Guest packages seen: qubes-core-agent-4.3.48-1.fc44.x86_64, qubes-core-qrexec-4.3.15-1.fc44.x86_64, qubes-gui-agent-4.3.21-1.fc44.x86_64.

A = stock template clone, B = patched template clone. Times in seconds. "B-A" is the per-round paired difference; negative means B was faster.

## Verdicts

| check | verdict | detail |
|---|---|---|
| V1 fresh AppVM, first app sooner (app_s) | **INCONCLUSIVE** | median delta -0.018 s, B faster in 6/10 pairs |
| V2 preloaded disposable, first use not slower (first_use_s) | **PASS** | no regression: median delta -0.036 s, B slower in 2/10 pairs |
| V3 qube start unchanged (start_s) | **PASS** | median delta -0.058 s over 10 pairs |
| V4 fresh disposable, first app sooner (first_use_s) | **FAIL** | median delta +0.027 s, B faster in 4/10 pairs |
| M1 mechanism: fork server right after the session target only in B | **PASS** | A median 0.254 s; B <= 0.10 s in 20/20 runs |
| M4 no fork server ignores SIGINT/SIGQUIT | **PASS** | 0 of 60 valid runs affected |

## Fresh AppVM: qube start, then the first app (questions a and c)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| qvm-run -> probe window (s) | 10 | 1.836 | 1.745-1.896 | 10 | 1.800 | 1.734-1.931 | 10 | -0.018 | -0.130..0.123 | 6/10 |
| qvm-run returned (WaitForSession done) (s) | 10 | 1.429 | 1.308-1.537 | 10 | 1.129 | 1.095-1.338 | 10 | -0.220 | -0.409..-0.125 | 10/10 |
| qvm-start duration (s) | 10 | 6.493 | 6.300-6.861 | 10 | 6.586 | 6.288-6.740 | 10 | -0.058 | -0.294..0.407 | 5/10 |
| qvm-start -> probe window (s) | 10 | 8.373 | 8.055-8.730 | 10 | 8.350 | 8.023-8.671 | 10 | -0.065 | -0.300..0.530 | 6/10 |
| guest: session target -> fork server (s) | 10 | 0.253 | 0.237-0.291 | 10 | -0.002 | -0.007-0.003 | 10 | -0.255 | -0.294..-0.234 | 10/10 |
| guest: session target -> probe runs (s) | 10 | 0.601 | 0.581-0.637 | 10 | 0.307 | 0.253-0.403 | 10 | -0.292 | -0.369..-0.193 | 10/10 |
| guest: probe runs -> autostart done (s) | 10 | -0.190 | -0.220--0.120 | 10 | 0.180 | 0.090-0.240 | 10 | 0.350 | 0.250..0.450 | 0/10 |
| guest: first WaitForSession done -> autostart done (s) | 10 | 0.130 | 0.020-0.170 | 10 | 0.430 | 0.380-0.470 | 10 | 0.310 | 0.210..0.410 | 0/10 |

Host busy before runs: median 3.2 %, max 3.2 %; idle wait timed out in 0 runs.

Autostart still running when the probe started: A 0/10, B 10/10 runs.

## Preloaded disposable: first use and refill (question b)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| request -> probe window (s) | 10 | 1.751 | 1.675-2.284 | 10 | 1.693 | 1.628-2.064 | 10 | -0.036 | -0.220..0.030 | 8/10 |
| request -> new preload ready (s) | 10 | 12.183 | 12.133-13.145 | 10 | 12.145 | 12.046-12.560 | 10 | -0.066 | -0.584..0.037 | 7/10 |
| guest: session target -> fork server (s) | 10 | 0.256 | 0.223-0.307 | 10 | -0.002 | -0.005-0.002 | 10 | -0.257 | -0.310..-0.227 | 10/10 |
| guest: session target -> probe runs (s) | 10 | 0.550 | 0.467-0.586 | 10 | 0.268 | 0.239-0.347 | 10 | -0.290 | -0.328..-0.120 | 10/10 |
| guest: unpause -> autostart done (s) | 10 | 1.339 | 1.216-1.920 | 10 | 1.399 | 1.275-1.839 | 10 | 0.061 | -0.080..0.230 | 1/10 |
| guest: probe runs -> autostart done (s) | 10 | -0.145 | -0.190--0.080 | 10 | 0.220 | 0.170-0.310 | 10 | 0.370 | 0.270..0.460 | 0/10 |

Host busy before runs: median 3.2 %, max 3.2 %; idle wait timed out in 0 runs.

Session target reached before the preload was paused: A 0/10, B 0/10 runs. Autostart still running when the probe started: A 0/10, B 10/10 runs. Preloads used: 20 of 20 runs.

## Disposable without preloading (first app in a fresh disposable)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| request -> probe window (s) | 10 | 8.453 | 8.332-8.909 | 10 | 8.532 | 8.237-8.698 | 10 | 0.027 | -0.456..0.264 | 4/10 |
| guest: session target -> fork server (s) | 10 | 0.254 | 0.241-0.273 | 10 | -0.001 | -0.004-0.006 | 10 | -0.255 | -0.277..-0.243 | 10/10 |
| guest: session target -> probe runs (s) | 10 | 0.588 | 0.549-0.621 | 10 | 0.255 | 0.221-0.409 | 10 | -0.342 | -0.383..-0.186 | 10/10 |
| guest: probe runs -> autostart done (s) | 10 | -0.200 | -0.220--0.120 | 10 | 0.200 | 0.070-0.230 | 10 | 0.405 | 0.260..0.420 | 0/10 |

Host busy before runs: median 1.6 %, max 3.2 %; idle wait timed out in 0 runs.

Autostart still running when the probe started: A 0/10, B 10/10 runs.
