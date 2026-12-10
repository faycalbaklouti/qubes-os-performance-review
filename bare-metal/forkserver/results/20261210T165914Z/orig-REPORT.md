# perf2fork A/B report

Records: 60 (valid 20, excluded 40). Run ids: 20261210T165914Z. Hosts: dom0.
Guest packages seen: qubes-core-agent-4.3.48-1.fc44.x86_64, qubes-core-qrexec-4.3.15-1.fc44.x86_64, qubes-gui-agent-4.3.21-1.fc44.x86_64.

A = stock template clone, B = patched template clone. Times in seconds. "B-A" is the per-round paired difference; negative means B was faster.

## Verdicts

| check | verdict | detail |
|---|---|---|
| V1 fresh AppVM, first app sooner (app_s) | **INCONCLUSIVE** | median delta -0.018 s, B faster in 6/10 pairs |
| V3 qube start unchanged (start_s) | **PASS** | median delta -0.058 s over 10 pairs |
| M1 mechanism: fork server right after the session target only in B | **PASS** | A median 0.253 s; B <= 0.10 s in 10/10 runs |
| M4 no fork server ignores SIGINT/SIGQUIT | **PASS** | 0 of 20 valid runs affected |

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

## Excluded runs

| scenario | arm | round | reasons |
|---|---|---|---|
| preload | a | 1 | 2 fork servers |
| preload | b | 1 | 2 fork servers |
| preload | a | 2 | 2 fork servers |
| preload | b | 2 | 2 fork servers |
| preload | a | 3 | 2 fork servers |
| preload | b | 3 | 2 fork servers |
| preload | a | 4 | 2 fork servers |
| preload | b | 4 | 2 fork servers |
| preload | a | 5 | 2 fork servers |
| preload | b | 5 | 2 fork servers |
| preload | a | 6 | 2 fork servers |
| preload | b | 6 | 2 fork servers |
| preload | a | 7 | 2 fork servers |
| preload | b | 7 | 2 fork servers |
| preload | a | 8 | 2 fork servers |
| preload | b | 8 | 2 fork servers |
| preload | a | 9 | 2 fork servers |
| preload | b | 9 | 2 fork servers |
| preload | a | 10 | 2 fork servers |
| preload | b | 10 | 2 fork servers |
| cold | a | 1 | 2 fork servers |
| cold | b | 1 | 2 fork servers |
| cold | a | 2 | 2 fork servers |
| cold | b | 2 | 2 fork servers |
| cold | a | 3 | 2 fork servers |
| cold | b | 3 | 2 fork servers |
| cold | a | 4 | 2 fork servers |
| cold | b | 4 | 2 fork servers |
| cold | a | 5 | 2 fork servers |
| cold | b | 5 | 2 fork servers |
| cold | a | 6 | 2 fork servers |
| cold | b | 6 | 2 fork servers |
| cold | a | 7 | 2 fork servers |
| cold | b | 7 | 2 fork servers |
| cold | a | 8 | 2 fork servers |
| cold | b | 8 | 2 fork servers |
| cold | a | 9 | 2 fork servers |
| cold | b | 9 | 2 fork servers |
| cold | a | 10 | 2 fork servers |
| cold | b | 10 | 2 fork servers |
