### Real GUI session, windows mapped in dom0 (e2e)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure | dom0 Xorg CPU % | qubes-guid CPU % |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 1 [1-1] | - | 0.01 [0.00-0.02] | 0.01 [0.00-0.02] |
| idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 0 [0-0] | - | 0.00 [0.00-0.00] | 0.01 [0.00-0.04] |
| idle | change |  | - | - |  |  |  |  | - | - |
| term | stock | 3 | 2.39 [2.37-2.40] | 0.69 [0.67-0.70] | 59 [53-64] | 20.6 [20.5-20.6] | 69 [64-71] | terminal CPU 0.7 [0.7-0.7] | 0.54 [0.54-0.54] | 0.08 [0.07-0.09] |
| term | patched | 3 | 1.57 [1.55-1.57] | 0.03 [0.02-0.05] | 0 [0-0] | none seen | 1 [1-1] | terminal CPU 0.7 [0.7-0.8] | 0.55 [0.52-0.57] | 0.09 [0.07-0.10] |
| term | change |  | -34 % | -95 % |  |  |  |  | +1 % | +4 % |
| gtkimg | stock | 3 | 9.16 [9.04-9.27] | 3.35 [3.22-3.42] | 263 [260-269] | 77.4 [77.4-77.5] | 24 [24-24] | 30.1 [30.1-30.1] frames/s | 2.24 [2.22-2.25] | 0.38 [0.34-0.42] |
| gtkimg | patched | 3 | 5.06 [5.02-5.12] | 0.22 [0.20-0.22] | 0 [0-0] | none seen | 1 [1-1] | 30.1 [30.1-30.2] frames/s | 2.30 [2.29-2.32] | 0.44 [0.40-0.47] |
| gtkimg | change |  | -45 % | -94 % |  |  |  |  | +3 % | +15 % |
| browser | stock | 3 | 2.47 [2.45-2.50] | 0.17 [0.17-0.17] | 0 [0-0] | none seen | 9 [9-9] | 21.4 [21.4-21.5] frames/s | 2.35 [2.32-2.37] | 0.38 [0.37-0.40] |
| browser | patched | 3 | 2.46 [2.45-2.50] | 0.14 [0.12-0.15] | 0 [0-0] | none seen | 1 [1-1] | 21.5 [21.5-21.5] frames/s | 2.37 [2.35-2.40] | 0.38 [0.37-0.39] |
| browser | change |  | -0 % | -19 % |  |  |  |  | +1 % | -1 % |

Verdicts (kit rules, TEST-PLAN.md):

- idle: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a; dom0 Xorg no clear difference (-100%, ranges overlap or change < 10%); qubes-guid no clear difference (+100%, ranges overlap or change < 10%).
- term: runs ok (3+3 valid windows); same work ok (terminal CPU 0.70% vs 0.73%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -34%); Xorg kernel time LOWER (ranges do not overlap, -95%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (+4%, ranges overlap or change < 10%).
- gtkimg: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -45%); Xorg kernel time LOWER (ranges do not overlap, -94%); dom0 Xorg no clear difference (+3%, ranges overlap or change < 10%); qubes-guid no clear difference (+15%, ranges overlap or change < 10%).
- browser: runs ok (3+3 valid windows); same work ok (fps 21.4 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (-0%, ranges overlap or change < 10%); Xorg kernel time LOWER (ranges do not overlap, -19%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (-1%, ranges overlap or change < 10%).

### Lab method, private Xorg :1 in the qube (private)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure |
|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 1 [1-1] | - |
| idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 0 [0-0] | - |
| idle | change |  | - | - |  |  |  |  |
| term | stock | 3 | 2.80 [2.80-2.80] | 0.92 [0.87-0.97] | 75 [73-76] | 32.5 [32.4-32.6] | 71 [71-71] | terminal CPU 0.7 [0.6-0.7] |
| term | patched | 3 | 1.61 [1.60-1.65] | 0.02 [0.02-0.02] | 0 [0-0] | none seen | 1 [1-1] | terminal CPU 0.7 [0.6-0.7] |
| term | change |  | -42 % | -97 % |  |  |  |  |
| gtkimg | stock | 3 | 7.19 [7.14-7.22] | 2.98 [2.92-3.07] | 231 [227-237] | 77.4 [77.4-77.5] | 24 [24-24] | 30.1 [30.1-30.1] frames/s |
| gtkimg | patched | 3 | 3.56 [3.55-3.57] | 0.14 [0.12-0.15] | 0 [0-0] | none seen | 1 [1-1] | 30.1 [30.1-30.1] frames/s |
| gtkimg | change |  | -51 % | -95 % |  |  |  |  |
| browser | stock | 3 | 1.04 [1.02-1.05] | 0.11 [0.10-0.12] | 0 [0-0] | none seen | 9 [9-9] | 21.5 [21.4-21.5] frames/s |
| browser | patched | 3 | 1.07 [1.07-1.07] | 0.10 [0.10-0.10] | 0 [0-0] | none seen | 1 [1-1] | 21.5 [21.4-21.5] frames/s |
| browser | change |  | +3 % | -8 % |  |  |  |  |

Verdicts (kit rules, TEST-PLAN.md):

- idle: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a.
- term: runs ok (3+3 valid windows); same work ok (terminal CPU 0.67% vs 0.67%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -42%); Xorg kernel time LOWER (ranges do not overlap, -97%).
- gtkimg: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, -0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -51%); Xorg kernel time LOWER (ranges do not overlap, -95%).
- browser: runs ok (3+3 valid windows); same work ok (fps 21.5 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (+3%, ranges overlap or change < 10%); Xorg kernel time no clear difference (-8%, ranges overlap or change < 10%).

<details><summary>Every measurement window (in run order)</summary>

| Window | Valid | Loaded driver | Xorg CPU % | kernel % | maps seen | churn MB/s | live maps | workload CPU % | frames/s | dom0 Xorg % | guid % | visible colours |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private-idle-1-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-1-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-idle-2-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-2-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-idle-3-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-3-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-term-1-stock | yes | 960ee301 | 2.80 | 0.87 | 73 | 32.6 | 71 | 0.7 | - | - | - | - |
| private-term-1-patched | yes | ad6637bd | 1.60 | 0.02 | 0 | none seen | 1 | 0.7 | - | - | - | - |
| private-term-2-stock | yes | 960ee301 | 2.80 | 0.90 | 75 | 32.4 | 71 | 0.6 | - | - | - | - |
| private-term-2-patched | yes | ad6637bd | 1.60 | 0.02 | 0 | none seen | 1 | 0.6 | - | - | - | - |
| private-term-3-stock | yes | 960ee301 | 2.80 | 0.97 | 76 | 32.5 | 71 | 0.7 | - | - | - | - |
| private-term-3-patched | yes | ad6637bd | 1.65 | 0.02 | 0 | none seen | 1 | 0.7 | - | - | - | - |
| private-gtkimg-1-stock | yes | 960ee301 | 7.19 | 2.92 | 230 | 77.4 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-1-patched | yes | ad6637bd | 3.55 | 0.15 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-2-stock | yes | 960ee301 | 7.22 | 3.07 | 237 | 77.4 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-2-patched | yes | ad6637bd | 3.55 | 0.12 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-3-stock | yes | 960ee301 | 7.14 | 2.95 | 227 | 77.5 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-3-patched | yes | ad6637bd | 3.57 | 0.15 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-browser-1-stock | yes | 960ee301 | 1.05 | 0.10 | 0 | none seen | 9 | 36.8 | 21.5 | - | - | - |
| private-browser-1-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.5 | - | - | - |
| private-browser-2-stock | yes | 960ee301 | 1.05 | 0.12 | 0 | none seen | 9 | 36.2 | 21.4 | - | - | - |
| private-browser-2-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.4 | - | - | - |
| private-browser-3-stock | yes | 960ee301 | 1.02 | 0.10 | 0 | none seen | 9 | 36.1 | 21.5 | - | - | - |
| private-browser-3-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.5 | - | - | - |
| e2e-idle-1-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.00 | 0.02 | - |
| e2e-idle-1-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-2-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-2-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-3-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.02 | 0.00 | - |
| e2e-idle-3-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.04 | - |
| e2e-term-1-stock | yes | 960ee301 | 2.37 | 0.70 | 60 | 20.5 | 71 | 0.7 | - | 0.54 | 0.07 | 415 |
| e2e-term-1-patched | yes | ad6637bd | 1.57 | 0.05 | 0 | none seen | 1 | 0.7 | - | 0.52 | 0.10 | 181 |
| e2e-term-2-stock | yes | 960ee301 | 2.40 | 0.70 | 53 | 20.6 | 64 | 0.7 | - | 0.54 | 0.09 | 181 |
| e2e-term-2-patched | yes | ad6637bd | 1.57 | 0.02 | 0 | none seen | 1 | 0.8 | - | 0.57 | 0.09 | 415 |
| e2e-term-3-stock | yes | 960ee301 | 2.40 | 0.67 | 64 | 20.6 | 71 | 0.7 | - | 0.54 | 0.09 | 415 |
| e2e-term-3-patched | yes | ad6637bd | 1.55 | 0.02 | 0 | none seen | 1 | 0.7 | - | 0.55 | 0.07 | 415 |
| e2e-gtkimg-1-stock | yes | 960ee301 | 9.16 | 3.42 | 261 | 77.4 | 24 | 1.5 | 30.1 | 2.22 | 0.42 | 67004 |
| e2e-gtkimg-1-patched | yes | ad6637bd | 5.02 | 0.20 | 0 | none seen | 1 | 1.5 | 30.1 | 2.32 | 0.40 | 67004 |
| e2e-gtkimg-2-stock | yes | 960ee301 | 9.04 | 3.22 | 269 | 77.4 | 24 | 1.5 | 30.1 | 2.25 | 0.39 | 66954 |
| e2e-gtkimg-2-patched | yes | ad6637bd | 5.12 | 0.22 | 0 | none seen | 1 | 1.5 | 30.2 | 2.29 | 0.47 | 67004 |
| e2e-gtkimg-3-stock | yes | 960ee301 | 9.27 | 3.42 | 260 | 77.5 | 24 | 1.5 | 30.1 | 2.24 | 0.34 | 66939 |
| e2e-gtkimg-3-patched | yes | ad6637bd | 5.05 | 0.22 | 0 | none seen | 1 | 1.5 | 30.1 | 2.30 | 0.45 | 67004 |
| e2e-browser-1-stock | yes | 960ee301 | 2.47 | 0.17 | 0 | none seen | 9 | 37.6 | 21.5 | 2.37 | 0.37 | 17079 |
| e2e-browser-1-patched | yes | ad6637bd | 2.50 | 0.12 | 0 | none seen | 1 | 37.9 | 21.5 | 2.37 | 0.37 | 17079 |
| e2e-browser-2-stock | yes | 960ee301 | 2.45 | 0.17 | 0 | none seen | 9 | 37.4 | 21.5 | 2.32 | 0.40 | 17079 |
| e2e-browser-2-patched | yes | ad6637bd | 2.45 | 0.15 | 0 | none seen | 1 | 37.1 | 21.5 | 2.35 | 0.37 | 17090 |
| e2e-browser-3-stock | yes | 960ee301 | 2.50 | 0.17 | 0 | none seen | 9 | 37.9 | 21.4 | 2.37 | 0.37 | 17079 |
| e2e-browser-3-patched | yes | ad6637bd | 2.45 | 0.15 | 0 | none seen | 1 | 37.3 | 21.5 | 2.40 | 0.39 | 17079 |

</details>
