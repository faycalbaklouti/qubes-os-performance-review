# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 15:34 UTC from `./bm-run/synthetic-recheck/faulty`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 36; valid: 34; invalid: 2.
- Invalid `e2e-term-2-patched`: loaded driver not verified (match=no).
- Invalid `e2e-gtkimg-3-patched`: not visible in dom0 (3 colours).
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| e2e | idle | stock | 3 | 0.08 [0.08-0.08] | 0.03 [0.03-0.03] | 0.05 [0.05-0.05] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 71.0 [71.0-71.0] | 0.00 [0.00-0.00] | - | 1.31 [1.29-1.34] | 0.50 [0.50-0.50] |
| e2e | idle | patched | 3 | 0.08 [0.08-0.08] | 0.03 [0.03-0.03] | 0.05 [0.05-0.05] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.00 [0.00-0.00] | - | 1.27 [1.26-1.28] | 0.50 [0.50-0.50] |
| e2e | term | stock | 3 | 2.48 [2.48-2.48] | 0.85 [0.85-0.85] | 1.62 [1.62-1.62] | 15.0 [15.0-15.0] | 31.50 [31.10-31.90] | 78.3 [73.0-81.0] | 71.0 [71.0-71.0] | 0.80 [0.80-0.80] | - | 1.30 [1.28-1.32] | 0.50 [0.50-0.50] |
| e2e | term | patched | 2 | 1.48 [1.48-1.48] | 0.10 [0.10-0.10] | 1.38 [1.38-1.38] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.80 [0.80-0.80] | - | 1.33 [1.32-1.33] | 0.50 [0.50-0.50] |
| e2e | gtkimg | stock | 3 | 6.20 [6.07-6.30] | 2.23 [2.17-2.27] | 3.97 [3.90-4.03] | 15.0 [15.0-15.0] | 111.47 [110.00-112.50] | 888.0 [837.0-966.0] | 71.0 [71.0-71.0] | 8.83 [8.80-8.90] | 30.0 [30.0-30.0] | 1.30 [1.28-1.32] | 0.50 [0.50-0.50] |
| e2e | gtkimg | patched | 2 | 3.55 [3.50-3.60] | 0.30 [0.30-0.30] | 3.25 [3.20-3.30] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 8.85 [8.80-8.90] | 30.0 [30.0-30.0] | 1.31 [1.29-1.32] | 0.50 [0.50-0.50] |
| e2e | browser | stock | 3 | 2.47 [2.45-2.48] | 0.50 [0.50-0.50] | 1.97 [1.95-1.98] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 71.0 [71.0-71.0] | 11.93 [11.70-12.10] | 30.0 [30.0-30.0] | 1.28 [1.26-1.31] | 0.50 [0.50-0.50] |
| e2e | browser | patched | 3 | 2.50 [2.48-2.52] | 0.49 [0.47-0.50] | 2.01 [1.98-2.05] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 12.07 [11.60-12.30] | 25.5 [25.5-25.5] | 1.31 [1.27-1.34] | 0.50 [0.50-0.50] |
| private | term | stock | 3 | 2.44 [2.42-2.45] | 0.85 [0.82-0.88] | 1.59 [1.57-1.60] | 15.0 [15.0-15.0] | 31.17 [30.80-31.40] | 76.3 [72.0-84.0] | 71.0 [71.0-71.0] | 0.80 [0.80-0.80] | - | - | - |
| private | term | patched | 3 | 1.45 [1.43-1.50] | 0.10 [0.10-0.10] | 1.35 [1.32-1.40] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.80 [0.80-0.80] | - | - | - |
| private | gtkimg | stock | 3 | 6.29 [6.28-6.30] | 2.23 [2.20-2.25] | 4.07 [4.03-4.10] | 15.0 [15.0-15.0] | 111.23 [109.30-112.40] | 928.7 [896.0-987.0] | 71.0 [71.0-71.0] | 9.07 [8.90-9.20] | 30.0 [30.0-30.0] | - | - |
| private | gtkimg | patched | 3 | 3.57 [3.50-3.65] | 0.30 [0.30-0.30] | 3.27 [3.20-3.35] | 15.0 [15.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 9.03 [8.80-9.20] | 30.0 [30.0-30.0] | - | - |

## Verdicts

- **e2e / idle**: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU no clear difference (+0%, ranges overlap or change < 10%); Xorg kernel time no clear difference (+0%, ranges overlap or change < 10%); dom0 Xorg no clear difference (-3%, ranges overlap or change < 10%); qubes-guid no clear difference (+0%, ranges overlap or change < 10%).
- **e2e / term**: runs INSUFFICIENT (3 stock, 2 patched valid windows; need 3 each); same work ok (terminal CPU 0.80% vs 0.80%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -40%); Xorg kernel time LOWER (ranges do not overlap, -88%); dom0 Xorg no clear difference (+2%, ranges overlap or change < 10%); qubes-guid no clear difference (+0%, ranges overlap or change < 10%).
- **e2e / gtkimg**: runs INSUFFICIENT (3 stock, 2 patched valid windows; need 3 each); same work ok (fps 30.0 vs 30.0, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -43%); Xorg kernel time LOWER (ranges do not overlap, -87%); dom0 Xorg no clear difference (+0%, ranges overlap or change < 10%); qubes-guid no clear difference (+0%, ranges overlap or change < 10%).
- **e2e / browser**: runs ok (3+3 valid windows); same work NOT SAME WORK (fps 30.0 vs 25.5, -15.0%); grant churn report only; Xorg CPU no clear difference (+1%, ranges overlap or change < 10%); Xorg kernel time no clear difference (-2%, ranges overlap or change < 10%); dom0 Xorg no clear difference (+3%, ranges overlap or change < 10%); qubes-guid no clear difference (+0%, ranges overlap or change < 10%).
- **private / term**: runs ok (3+3 valid windows); same work ok (terminal CPU 0.80% vs 0.80%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -41%); Xorg kernel time LOWER (ranges do not overlap, -88%).
- **private / gtkimg**: runs ok (3+3 valid windows); same work ok (fps 30.0 vs 30.0, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -43%); Xorg kernel time LOWER (ranges do not overlap, -87%).

## Headline (TEST-PLAN.md, section "Claim")

- NOT SHOWN: runs INSUFFICIENT (3 stock, 2 patched valid windows; need 3 each); xorg_cpu_change -40.4040404040404; xorg_cpu LOWER (ranges do not overlap, -40%); xorg_sys_change -88.23529411764706; xorg_sys LOWER (ranges do not overlap, -88%); dom0 dom0 Xorg no clear difference (+2%, ranges overlap or change < 10%); qubes-guid no clear difference (+0%, ranges overlap or change < 10%)
- Possible regressions: e2e/browser frame rate NOT SAME WORK (fps 30.0 vs 25.5, -15.0%).

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **FAIL**
- PASS normal (resized, remapped, client pixmap at 110,110): patched (8,8)=11aa33 (110,110)=3355ff (260,170)=11aa33 (512,332)=11aa33; stock identical
- FAIL ARGB depth 32 (resized): patched (8,8)=000000 (110,110)=000000 (150,110)=000000 (292,212)=000000; stock different: {(8, 8): '2266cc', (150, 110): '2266cc', (292, 212): '2266cc', (110, 110): '2266cc'}
- PASS override-redirect (resized): patched (8,8)=cc8800 (110,110)=cc8800 (120,70)=cc8800 (232,132)=cc8800; stock identical
- PASS shaped: patched (8,8)=9933cc (110,110)=9933cc (120,80)=9933cc (232,152)=11aa33; stock identical
- PASS tray icon (GTK status icon): patched ['6b6b6b x288,bdbdbd x288']; stock ['6b6b6b x288,bdbdbd x288']
- PASS dom0-resized terminal shows content: distinct colours patched [212], stock [212]
- PASS no window-dump errors, agent alive (stock): granted mappings: 76, pages 1150, by size (pages:count) [(1, 68), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (715, 1)]; error counters [0, 0, 0, 0, 0]
- PASS no window-dump errors, agent alive (patched): granted mappings: 7, pages 1063, by size (pages:count) [(1, 2), (33, 1), (38, 1), (65, 1), (173, 1), (715, 1)]; error counters [0, 0, 0, 0, 0]
- Qube grants with stock: granted mappings: 76, pages 1150, by size (pages:count) [(1, 68), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (715, 1)]
- Qube grants with patched: granted mappings: 7, pages 1063, by size (pages:count) [(1, 2), (33, 1), (38, 1), (65, 1), (173, 1), (715, 1)]

## Restore

- NOT RUN: no RESTORED line in restore.txt
