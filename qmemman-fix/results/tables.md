### #11121 log replay (82 s, 1 GiB/s balloons)

| variant | rebalances | mem-set calls | target writes that changed nothing | gross target movement | lock held | mean / p95 wait for the lock | stuck balances | min headroom | qube-s below pref-15MiB | avail file error mean / max |
|---|---|---|---|---|---|---|---|---|---|---|
| base | 337 (+0%) | 2696 (+0%) | 1274 | 179.1 GiB (+0%) | 82% | 112 / 354 ms | 0 | +133 MiB | 0.0 | 256 / 528 MiB |
| skip0001 | 337 (+0%) | 1422 (-47%) | 0 | 179.1 GiB (+0%) | 82% | 112 / 354 ms | 0 | +133 MiB | 0.0 | 256 / 528 MiB |
| fixA | 336 (-0%) | 2688 (-0%) | 1271 | 178.7 GiB (-0%) | 82% | 111 / 352 ms | 0 | +133 MiB | 0.0 | 246 / 528 MiB |
| rl N=3s | 28 (-92%) | 218 (-92%) | 100 | 25.9 GiB (-86%) | 13% | 21 / 188 ms | 5 | +133 MiB | 0.0 | 16 / 439 MiB |
| rl N=5s | 17 (-95%) | 135 (-95%) | 59 | 29.0 GiB (-84%) | 13% | 36 / 335 ms | 6 | +133 MiB | 0.0 | 29 / 695 MiB |
| rl N=10s | 9 (-97%) | 70 (-97%) | 33 | 7.5 GiB (-96%) | 4% | 5 / 0 ms | 1 | +133 MiB | 0.0 | 0 / 3 MiB |
| full N=2s | 40 (-88%) | 312 (-88%) | 141 | 59.2 GiB (-67%) | 27% | 81 / 495 ms | 17 | +133 MiB | 0.0 | 0 / 6 MiB |
| full N=3s | 28 (-92%) | 218 (-92%) | 100 | 25.9 GiB (-86%) | 13% | 21 / 188 ms | 5 | +133 MiB | 0.0 | 16 / 439 MiB |
| full N=5s | 17 (-95%) | 135 (-95%) | 59 | 29.0 GiB (-84%) | 13% | 36 / 335 ms | 6 | +133 MiB | 0.0 | 29 / 695 MiB |
| full N=10s | 9 (-97%) | 70 (-97%) | 33 | 7.5 GiB (-96%) | 4% | 5 / 0 ms | 1 | +133 MiB | 0.0 | 0 / 3 MiB |

instant-balloon replay (comparable to the earlier verify-fable replay): base 356 rebalances / 182.8 GiB; skip0001 356 rebalances / 182.8 GiB; fixA 350 rebalances / 182.2 GiB; rl N=3 28 rebalances / 24.4 GiB; rl N=5 17 rebalances / 26.1 GiB; rl N=10 9 rebalances / 8.6 GiB; full N=2 40 rebalances / 60.1 GiB; full N=3 28 rebalances / 24.4 GiB; full N=5 17 rebalances / 26.1 GiB; full N=10 9 rebalances / 8.6 GiB

### User's machine (REAL-HW own meminfo trace + matched model of the rest)

| trace | variant | busy qube: target writes (own / foreign) | busy qube gross | system rebalances | system gross | min headroom | qube-s below pref-15MiB |
|---|---|---|---|---|---|---|---|
| rh-target-watch.txt | base | 184 (89 / 95) +0% | 6777 MiB +0% | 184 +0% | 32.9 GiB +0% | +213 MiB | 0.0 |
| rh-target-watch.txt | fixA | 116 (36 / 80) -37% | 6129 MiB -10% | 116 -37% | 29.5 GiB -10% | +186 MiB | 0.0 |
| rh-target-watch.txt | full N=3s | 39 (1 / 38) -79% | 3112 MiB -54% | 39 -79% | 17.9 GiB -45% | +135 MiB | 0.0 |
| rh-target-watch.txt | full N=5s | 24 (1 / 23) -87% | 2043 MiB -70% | 24 -87% | 14.8 GiB -55% | +96 MiB | 0.0 |
| rh-target-watch.txt | full N=10s | 12 (1 / 11) -93% | 818 MiB -88% | 12 -93% | 9.9 GiB -70% | +81 MiB | 0.0 |
| rh-5min.txt | base | 294 (93 / 201) +0% | 7186 MiB +0% | 294 +0% | 50.2 GiB +0% | +0 MiB | 0.0 |
| rh-5min.txt | fixA | 188 (21 / 167) -36% | 5827 MiB -19% | 188 -36% | 44.4 GiB -12% | +0 MiB | 0.0 |
| rh-5min.txt | full N=3s | 93 (4 / 89) -68% | 4314 MiB -40% | 93 -68% | 32.8 GiB -35% | -29 MiB | 0.1 |
| rh-5min.txt | full N=5s | 59 (3 / 56) -80% | 3046 MiB -58% | 59 -80% | 27.0 GiB -46% | -29 MiB | 0.1 |
| rh-5min.txt | full N=10s | 31 (2 / 29) -89% | 2367 MiB -67% | 31 -89% | 22.2 GiB -56% | -36 MiB | 0.1 |

### Synthetic stress cases (base vs patch, N = 5 s; N = 3 / 10 s in stress.txt)

| case | rebalances | gross target movement | lock held | min headroom (all qubes) | qube-s below pref-15MiB | qube-s with memory < demand | extra |
|---|---|---|---|---|---|---|---|
| grow+1GiB/2s 32G | 404 -> 14 | 192.2 -> 21.0 GiB | 100% -> 9% | +925 -> +742 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 | dom_headroom_min_mib 1145.7943334579468 -> 742.3453826904297 |
| grow+1GiB/2s 16G | 481 -> 22 | 121.1 -> 18.1 GiB | 89% -> 8% | -59 -> -43 MiB | 1.0 -> 0.6 | 0.0 -> 0.0 | dom_headroom_min_mib -58.84052562713623 -> -33.011807441711426 |
| grow+1GiB/2s 16G tight | 468 -> 105 | 103.9 -> 38.8 GiB | 79% -> 23% | -123 -> -131 MiB | 7.5 -> 9.7 | 0.0 -> 0.0 | dom_headroom_min_mib -7.820855140686035 -> -58.893107414245605 |
| vmstart 16G | 313 -> 12 | 80.5 -> 9.0 GiB | 83% -> 7% | -45 -> -45 MiB | 0.4 -> 0.6 | 0.0 -> 0.0 | vm_ok True -> True; balloon_s 0.1 -> 0.1; deferred False -> True |
| vmstart 1000M tight | 291 -> 21 | 65.4 -> 11.7 GiB | 71% -> 10% | -38 -> -58 MiB | 0.6 -> 1.0 | 0.0 -> 0.0 | vm_ok True -> True; balloon_s 0.2 -> 0.2; deferred False -> True |
| vmstart 2500M tight | 292 -> 10 | 65.8 -> 5.4 GiB | 70% -> 4% | +40 -> +40 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 | vm_ok False -> False; balloon_s 0.0 -> 0.0; deferred False -> True |
| low-mem 16G/10q | 854 -> 47 | 197.0 -> 34.7 GiB | 86% -> 9% | -36 -> -32 MiB | 0.7 -> 1.2 | 0.0 -> 0.0 |  |
| 30 qubes 64G | 938 -> 24 | 320.8 -> 43.9 GiB | 100% -> 7% | +192 -> +191 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 |  |
| all at maxmem 64G | 775 -> 0 | 0.0 -> 0.0 GiB | 1% -> 1% | +1796 -> +1796 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 |  |
| busy writer 16G | 537 -> 11 | 193.6 -> 5.7 GiB | 53% -> 7% | +516 -> +516 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 | delay_s 0.12 -> 0.71 |
| shutdown+start 16G | 271 -> 12 | 82.0 -> 10.2 GiB | 67% -> 6% | -6 -> -6 MiB | 0.0 -> 0.0 | 0.0 -> 0.0 | vm_ok True -> True; balloon_s 0.1 -> 0.1; redistribute_delay_s 0.0 -> 0.15 |
