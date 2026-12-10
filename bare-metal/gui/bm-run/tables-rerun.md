### Real GUI session, windows mapped in dom0 (e2e)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure | dom0 Xorg CPU % | qubes-guid CPU % |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | (no valid windows) |
| term | (no valid windows) |
| gtkimg | stock | 3 | 9.89 [9.84-9.91] | 3.42 [3.35-3.47] | 262 [255-266] | 77.4 [77.4-77.4] | 24 [24-25] | 30.1 [30.1-30.1] frames/s | 23.63 [23.60-23.67] | 0.46 [0.42-0.50] |
| gtkimg | patched | 3 | 5.75 [5.72-5.77] | 0.18 [0.17-0.20] | 0 [0-0] | none seen | 1 [1-1] | 30.1 [30.1-30.1] frames/s | 23.86 [23.84-23.87] | 0.46 [0.45-0.47] |
| gtkimg | change |  | -42 % | -95 % |  |  |  |  | +1 % | +1 % |
| browser | (no valid windows) |

Verdicts (kit rules, TEST-PLAN.md):

- gtkimg: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -42%); Xorg kernel time LOWER (ranges do not overlap, -95%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (+1%, ranges overlap or change < 10%).

### Lab method, private Xorg :1 in the qube (private)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure |
|---|---|---|---|---|---|---|---|---|
| idle | (no valid windows) |
| term | (no valid windows) |
| gtkimg | (no valid windows) |
| browser | (no valid windows) |

Verdicts (kit rules, TEST-PLAN.md):


<details><summary>Every measurement window (in run order)</summary>

| Window | Valid | Loaded driver | Xorg CPU % | kernel % | maps seen | churn MB/s | live maps | workload CPU % | frames/s | dom0 Xorg % | guid % | visible colours |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| e2e-gtkimg-1-patched | yes | ad6637bd | 5.72 | 0.17 | 0 | none seen | 1 | 1.7 | 30.1 | 23.84 | 0.47 | 66939 |
| e2e-gtkimg-1-stock | yes | 960ee301 | 9.84 | 3.35 | 266 | 77.4 | 25 | 1.6 | 30.1 | 23.60 | 0.42 | 66939 |
| e2e-gtkimg-2-patched | yes | ad6637bd | 5.77 | 0.17 | 0 | none seen | 1 | 1.7 | 30.1 | 23.87 | 0.45 | 66939 |
| e2e-gtkimg-2-stock | yes | 960ee301 | 9.91 | 3.47 | 255 | 77.4 | 24 | 1.7 | 30.1 | 23.62 | 0.45 | 66939 |
| e2e-gtkimg-3-patched | yes | ad6637bd | 5.77 | 0.20 | 0 | none seen | 1 | 1.7 | 30.1 | 23.87 | 0.47 | 66939 |
| e2e-gtkimg-3-stock | yes | 960ee301 | 9.91 | 3.45 | 266 | 77.4 | 24 | 1.6 | 30.1 | 23.67 | 0.50 | 66939 |

</details>
