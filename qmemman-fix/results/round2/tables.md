### #11121 log, open-loop replay (82 s, 1 GiB/s balloons)

| variant | rebalances | target writes (unchanged) | gross target movement | lock held | lock wait mean / p95 / max | stuck balances | timer runs | min headroom | avail file error mean / max |
|---|---|---|---|---|---|---|---|---|---|
| base | 337 (+0%) | 2696 (1274) | 179.1 GiB (+0%) | 82% | 112 / 354 / 602 ms | 0 | 0 | +133 MiB | 256 / 528 MiB |
| fixA | 336 (-0%) | 2688 (1271) | 178.7 GiB (-0%) | 82% | 111 / 352 / 602 ms | 0 | 0 | +133 MiB | 246 / 528 MiB |
| v1 N=5s | 17 (-95%) | 135 (59) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 29 / 695 MiB |
| final N=2s | 40 (-88%) | 312 (141) | 59.2 GiB (-67%) | 27% | 81 / 495 / 894 ms | 17 | 39 | +133 MiB | 0 / 7 MiB |
| final N=3s | 28 (-92%) | 218 (100) | 25.9 GiB (-86%) | 13% | 21 / 188 / 597 ms | 5 | 27 | +133 MiB | 0 / 5 MiB |
| final N=5s | 17 (-95%) | 135 (59) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 0 / 5 MiB |
| final N=10s | 9 (-97%) | 70 (33) | 7.5 GiB (-96%) | 4% | 5 / 0 / 494 ms | 1 | 8 | +133 MiB | 0 / 3 MiB |
| series N=5s | 17 (-95%) | 76 (0) | 29.0 GiB (-84%) | 13% | 36 / 335 / 799 ms | 6 | 16 | +133 MiB | 0 / 5 MiB |

instant balloons: base 356 / 182.8 GiB; fixA 350 / 182.2 GiB; v1 N=5s 17 / 26.1 GiB; final N=2s 40 / 60.1 GiB; final N=3s 28 / 24.4 GiB; final N=5s 17 / 26.1 GiB; final N=10s 9 / 8.6 GiB; series N=5s 17 / 26.1 GiB

### User's machine (REAL-HW own meminfo trace + matched model of the rest)

| trace | variant | busy qube target writes (own / foreign) | busy qube gross | system rebalances | system gross | min headroom | qube-s below pref-15MiB | lock wait max |
|---|---|---|---|---|---|---|---|---|
| rh-target-watch.txt | base | 184 (89 / 95) +0% | 6777 MiB +0% | 184 +0% | 32.9 GiB +0% | +213 MiB | 0.0 | 197 ms |
| rh-target-watch.txt | fixA | 116 (36 / 80) -37% | 6129 MiB -10% | 116 -37% | 29.5 GiB -10% | +186 MiB | 0.0 | 197 ms |
| rh-target-watch.txt | v1 N=5s | 24 (1 / 23) -87% | 2043 MiB -70% | 24 -87% | 14.8 GiB -55% | +96 MiB | 0.0 | 295 ms |
| rh-target-watch.txt | final N=3s | 40 (1 / 39) -78% | 3761 MiB -44% | 40 -78% | 18.7 GiB -43% | +178 MiB | 0.0 | 294 ms |
| rh-target-watch.txt | final N=5s | 25 (3 / 22) -86% | 2925 MiB -57% | 25 -86% | 17.0 GiB -48% | +149 MiB | 0.0 | 299 ms |
| rh-target-watch.txt | final N=10s | 15 (1 / 14) -92% | 2582 MiB -62% | 15 -92% | 14.1 GiB -57% | +149 MiB | 0.0 | 298 ms |
| rh-target-watch.txt | series N=5s | 24 (2 / 22) -87% | 2925 MiB -57% | 25 -86% | 17.0 GiB -48% | +149 MiB | 0.0 | 299 ms |
| rh-5min.txt | base | 294 (93 / 201) +0% | 7186 MiB +0% | 294 +0% | 50.2 GiB +0% | +0 MiB | 0.0 | 124 ms |
| rh-5min.txt | fixA | 188 (21 / 167) -36% | 5827 MiB -19% | 188 -36% | 44.4 GiB -12% | +0 MiB | 0.0 | 124 ms |
| rh-5min.txt | v1 N=5s | 59 (3 / 56) -80% | 3046 MiB -58% | 59 -80% | 27.0 GiB -46% | -29 MiB | 0.1 | 198 ms |
| rh-5min.txt | final N=3s | 93 (4 / 89) -68% | 4314 MiB -40% | 93 -68% | 32.8 GiB -35% | -29 MiB | 0.1 | 199 ms |
| rh-5min.txt | final N=5s | 59 (5 / 54) -80% | 3046 MiB -58% | 59 -80% | 26.8 GiB -46% | -29 MiB | 0.1 | 198 ms |
| rh-5min.txt | final N=10s | 31 (2 / 29) -89% | 2345 MiB -67% | 31 -89% | 22.2 GiB -56% | -36 MiB | 0.1 | 202 ms |
| rh-5min.txt | series N=5s | 56 (4 / 52) -81% | 3046 MiB -58% | 59 -80% | 26.8 GiB -46% | -29 MiB | 0.1 | 198 ms |

### Synthetic stress cases: base -> v1 -> final (N = 5 s)

| case | rebalances | gross movement | lock held | lock wait max | min headroom | qube-s below pref-15MiB | qube-s memory < demand | extra |
|---|---|---|---|---|---|---|---|---|
| grow+1GiB/2s 32G | 404 -> 14 -> 17 | 192.2 -> 21.0 -> 24.0 GiB | 100% -> 9% -> 10% | 601 -> 995 -> 1099 ms | +925 -> +742 -> +893 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib 1146 -> 742 -> 1605 |
| grow+1GiB/2s 16G | 481 -> 22 -> 22 | 121.1 -> 18.1 -> 18.1 GiB | 89% -> 8% -> 8% | 296 -> 696 -> 696 ms | -59 -> -43 -> -43 MiB | 1.0 -> 0.6 -> 0.6 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib -59 -> -33 -> -33 |
| grow+1GiB/2s 16G tight | 468 -> 105 -> 105 | 103.9 -> 38.8 -> 38.8 GiB | 79% -> 23% -> 23% | 202 -> 299 -> 299 ms | -123 -> -131 -> -131 MiB | 7.5 -> 9.7 -> 9.7 | 0.0 -> 0.0 -> 0.0 | dom_headroom_min_mib -8 -> -59 -> -59 |
| vmstart 16G | 313 -> 12 -> 12 | 80.5 -> 9.0 -> 9.0 GiB | 83% -> 7% -> 7% | 396 -> 402 -> 402 ms | -45 -> -45 -> -45 MiB | 0.4 -> 0.6 -> 0.6 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.1 -> 0.1 -> 0.1; deferred False -> True -> True |
| vmstart 1000M tight | 290 -> 21 -> 22 | 65.3 -> 11.7 -> 11.4 GiB | 71% -> 10% -> 9% | 598 -> 593 -> 599 ms | -38 -> -58 -> -57 MiB | 0.6 -> 1.0 -> 0.6 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.2 -> 0.2 -> 0.2; deferred False -> True -> True |
| vmstart 2500M tight | 292 -> 10 -> 10 | 65.8 -> 5.4 -> 5.4 GiB | 70% -> 4% -> 4% | 202 -> 199 -> 199 ms | +40 -> +40 -> +40 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | vm_ok False -> False -> False; balloon_s 0.0 -> 0.0 -> 0.0; deferred False -> True -> True |
| low-mem 16G/10q | 854 -> 47 -> 47 | 197.0 -> 34.7 -> 34.7 GiB | 86% -> 9% -> 9% | 202 -> 201 -> 201 ms | -36 -> -32 -> -32 MiB | 0.7 -> 1.2 -> 1.2 | 0.0 -> 0.0 -> 0.0 |  |
| 30 qubes 64G | 938 -> 24 -> 24 | 320.8 -> 43.9 -> 43.9 GiB | 100% -> 7% -> 7% | 302 -> 300 -> 300 ms | +192 -> +191 -> +191 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 |  |
| all at maxmem 64G | 775 -> 0 -> 0 | 0.0 -> 0.0 -> 0.0 GiB | 1% -> 1% -> 1% | 2 -> 2 -> 2 ms | +1796 -> +1796 -> +1796 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 |  |
| busy writer 16G | 537 -> 11 -> 11 | 193.6 -> 5.7 -> 5.7 GiB | 53% -> 7% -> 7% | 1102 -> 1102 -> 1102 ms | +516 -> +516 -> +516 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | delay_s 0.12 -> 0.71 -> 0.71 |
| shutdown+start 16G | 271 -> 12 -> 12 | 82.0 -> 10.2 -> 10.2 GiB | 67% -> 6% -> 6% | 401 -> 401 -> 401 ms | -6 -> -6 -> -6 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | vm_ok True -> True -> True; balloon_s 0.1 -> 0.1 -> 0.1; redistribute_delay_s 0.0 -> 0.15 -> 0.15 |
| quiet set_mem+kill | 2 -> 1 -> 2 | 4.8 -> 2.0 -> 4.8 GiB | 5% -> 5% -> 5% | 3000 -> 3000 -> 3000 ms | +1796 -> +1796 -> +1796 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | freed_assigned_after_s 3.51 -> None -> 5.11; xen_free_at_end_mib 93 -> 3014 -> 93; timers 0 -> 10 -> 1 |
| quiet failed start | 2 -> 1 -> 2 | 4.0 -> 2.0 -> 4.0 GiB | 1% -> 1% -> 2% | 500 -> 500 -> 500 ms | +1591 -> +1622 -> +1622 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | freed_assigned_after_s None -> None -> 5.61; xen_free_at_end_mib 1114 -> 1123 -> 70; timers 0 -> 10 -> 2 |
| new qube in interval | 235 -> 10 -> 11 | 79.4 -> 6.9 -> 7.5 GiB | 72% -> 6% -> 7% | 401 -> 402 -> 402 ms | +72 -> +72 -> +72 MiB | 0.0 -> 0.0 -> 0.0 | 0.0 -> 0.0 -> 0.0 | expanded_after_first_meminfo_s -0.05 -> 0.72 -> -0.07 |
