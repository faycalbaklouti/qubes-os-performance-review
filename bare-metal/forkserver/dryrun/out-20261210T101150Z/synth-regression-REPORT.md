# perf2fork A/B report

Records: 60 (valid 57, excluded 3). Run ids: synthetic-regression. Hosts: synthetic.
Guest packages seen: qubes-gui-agent-4.3.21-1.fc44.x86_64.

A = stock template clone, B = patched template clone. Times in seconds. "B-A" is the per-round paired difference; negative means B was faster.

## Verdicts

| check | verdict | detail |
|---|---|---|
| V1 fresh AppVM, first app sooner (app_s) | **PASS** | median delta -0.416 s, B faster in 9/9 pairs |
| V2 preloaded disposable, first use not slower (first_use_s) | **FAIL** | regression: median delta +0.264 s, B slower in 9/9 pairs |
| V3 qube start unchanged (start_s) | **PASS** | median delta +0.010 s over 9 pairs |
| V4 fresh disposable, first app sooner (first_use_s) | **PASS** | median delta -0.416 s, B faster in 9/9 pairs |
| M1 mechanism: fork server right after the session target only in B | **PASS** | A median 0.516 s; B <= 0.10 s in 19/19 runs |
| M4 no fork server ignores SIGINT/SIGQUIT | **PASS** | 0 of 57 valid runs affected |

## Fresh AppVM: qube start, then the first app (questions a and c)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| qvm-run -> probe window (s) | 10 | 2.991 | 2.882-3.134 | 9 | 2.562 | 2.433-2.698 | 9 | -0.416 | -0.657..-0.265 | 9/9 |
| qvm-run returned (WaitForSession done) (s) | 10 | 2.726 | 2.571-2.815 | 9 | 2.257 | 2.134-2.377 | 9 | -0.447 | -0.671..-0.306 | 9/9 |
| qvm-start duration (s) | 10 | 4.595 | 4.552-4.678 | 9 | 4.618 | 4.489-4.665 | 9 | 0.010 | -0.155..0.087 | 3/9 |
| qvm-start -> probe window (s) | 10 | 7.631 | 7.472-7.742 | 9 | 7.136 | 7.010-7.329 | 9 | -0.432 | -0.709..-0.193 | 9/9 |
| guest: session target -> fork server (s) | 10 | 0.520 | 0.470-0.555 | 9 | 0.033 | 0.030-0.050 | 9 | -0.463 | -0.525..-0.436 | 9/9 |
| guest: session target -> probe runs (s) | 10 | 0.718 | 0.661-0.760 | 9 | 0.287 | 0.269-0.309 | 9 | -0.405 | -0.475..-0.375 | 9/9 |
| guest: probe runs -> autostart done (s) | 10 | -0.054 | -0.110-0.024 | 9 | 0.397 | 0.341-0.479 | 9 | 0.454 | 0.341..0.514 | 0/9 |

Host busy before runs: median 3.2 %, max 5.8 %; idle wait timed out in 0 runs.

Autostart still running when the probe started: A 3/10, B 9/9 runs.

## Preloaded disposable: first use and refill (question b)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| request -> probe window (s) | 9 | 2.211 | 2.104-2.286 | 10 | 2.493 | 2.444-2.595 | 9 | 0.264 | 0.158..0.454 | 0/9 |
| request -> new preload ready (s) | 9 | 9.382 | 9.128-10.063 | 10 | 9.429 | 9.059-9.549 | 9 | -0.040 | -0.593..0.421 | 6/9 |
| guest: session target -> fork server (s) | 9 | 0.496 | 0.449-0.534 | 10 | 0.040 | 0.032-0.047 | 9 | -0.459 | -0.493..-0.402 | 9/9 |
| guest: session target -> probe runs (s) | 9 | 0.950 | 0.950-0.950 | 10 | 0.430 | 0.430-0.430 | 9 | -0.520 | -0.520..-0.520 | 9/9 |
| guest: unpause -> autostart done (s) | 9 | 0.000 | 0.000-0.000 | 10 | 0.550 | 0.550-0.550 | 9 | 0.550 | 0.550..0.550 | 0/9 |
| guest: probe runs -> autostart done (s) | 9 | -25.560 | -36.701--21.316 | 10 | 0.400 | 0.400-0.400 | 9 | 25.960 | 21.716..37.101 | 0/9 |
| guest: first WaitForSession done -> autostart done (s) | 9 | -0.095 | -0.152--0.047 | 10 | 28.951 | 20.686-39.096 | 9 | 28.993 | 20.782..39.153 | 0/9 |

Host busy before runs: median 3.4 %, max 5.8 %; idle wait timed out in 0 runs.

Session target reached before the preload was paused: A 9/9, B 10/10 runs. Autostart still running when the probe started: A 0/9, B 10/10 runs. Preloads used: 19 of 19 runs.

## Disposable without preloading (first app in a fresh disposable)

| metric | A n | A median | A min-max | B n | B median | B min-max | pairs | median B-A | B-A min-max | B lower |
|---|---|---|---|---|---|---|---|---|---|---|
| request -> probe window (s) | 9 | 7.411 | 7.377-7.489 | 10 | 6.994 | 6.955-7.033 | 9 | -0.416 | -0.501..-0.370 | 9/9 |
| guest: session target -> fork server (s) | 9 | 0.516 | 0.460-0.543 | 10 | 0.038 | 0.031-0.049 | 9 | -0.467 | -0.504..-0.423 | 9/9 |
| guest: session target -> probe runs (s) | 9 | 0.706 | 0.658-0.739 | 10 | 0.289 | 0.268-0.298 | 9 | -0.418 | -0.457..-0.364 | 9/9 |
| guest: probe runs -> autostart done (s) | 9 | -0.044 | -0.110-0.004 | 10 | 0.418 | 0.362-0.458 | 9 | 0.457 | 0.358..0.538 | 0/9 |

Host busy before runs: median 3.5 %, max 5.9 %; idle wait timed out in 0 runs.

Autostart still running when the probe started: A 1/9, B 10/10 runs.

## Excluded runs

| scenario | arm | round | reasons |
|---|---|---|---|
| appvm | b | 3 | guest files do not match arm b |
| preload | a | 4 | a preloaded disposable was not used |
| cold | a | 5 | probe window not seen |
