# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 15:34 UTC from `./results/root_perf2bm-dom0`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 48; valid: 48; invalid: 0.
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| e2e | idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.00 [0.00-0.00] | - | 0.01 [0.00-0.02] | 0.01 [0.00-0.02] |
| e2e | idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | - | 0.00 [0.00-0.00] | 0.01 [0.00-0.04] |
| e2e | term | stock | 3 | 2.39 [2.37-2.40] | 0.69 [0.67-0.70] | 1.70 [1.67-1.72] | 17.0 [16.0-18.0] | 20.57 [20.50-20.60] | 59.0 [53.0-64.0] | 68.7 [64.0-71.0] | 0.70 [0.70-0.70] | - | 0.54 [0.54-0.54] | 0.08 [0.07-0.09] |
| e2e | term | patched | 3 | 1.57 [1.55-1.57] | 0.03 [0.02-0.05] | 1.53 [1.52-1.55] | 16.3 [15.0-17.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.73 [0.70-0.80] | - | 0.55 [0.52-0.57] | 0.09 [0.07-0.10] |
| e2e | gtkimg | stock | 3 | 9.16 [9.04-9.27] | 3.35 [3.22-3.42] | 5.80 [5.74-5.84] | 73.0 [65.0-78.0] | 77.43 [77.40-77.50] | 263.3 [260.0-269.0] | 24.0 [24.0-24.0] | 1.50 [1.50-1.50] | 30.1 [30.1-30.1] | 2.24 [2.22-2.25] | 0.38 [0.34-0.42] |
| e2e | gtkimg | patched | 3 | 5.06 [5.02-5.12] | 0.22 [0.20-0.22] | 4.85 [4.82-4.90] | 60.3 [59.0-63.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 1.50 [1.50-1.50] | 30.1 [30.1-30.2] | 2.30 [2.29-2.32] | 0.44 [0.40-0.47] |
| e2e | browser | stock | 3 | 2.47 [2.45-2.50] | 0.17 [0.17-0.17] | 2.30 [2.27-2.32] | 58.7 [56.0-61.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 9.0 [9.0-9.0] | 37.63 [37.40-37.90] | 21.4 [21.4-21.5] | 2.35 [2.32-2.37] | 0.38 [0.37-0.40] |
| e2e | browser | patched | 3 | 2.46 [2.45-2.50] | 0.14 [0.12-0.15] | 2.32 [2.30-2.37] | 56.3 [53.0-58.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 37.43 [37.10-37.90] | 21.5 [21.5-21.5] | 2.37 [2.35-2.40] | 0.38 [0.37-0.39] |
| private | idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.00 [0.00-0.00] | - | - | - |
| private | idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 0.0 [0.0-0.0] | 0.00 [0.00-0.00] | - | - | - |
| private | term | stock | 3 | 2.80 [2.80-2.80] | 0.92 [0.87-0.97] | 1.88 [1.82-1.92] | 19.7 [18.0-21.0] | 32.50 [32.40-32.60] | 74.7 [73.0-76.0] | 71.0 [71.0-71.0] | 0.67 [0.60-0.70] | - | - | - |
| private | term | patched | 3 | 1.61 [1.60-1.65] | 0.02 [0.02-0.02] | 1.59 [1.57-1.62] | 14.7 [14.0-15.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 0.67 [0.60-0.70] | - | - | - |
| private | gtkimg | stock | 3 | 7.19 [7.14-7.22] | 2.98 [2.92-3.07] | 4.20 [4.15-4.27] | 84.0 [80.0-87.0] | 77.43 [77.40-77.50] | 231.3 [227.0-237.0] | 24.0 [24.0-24.0] | 1.30 [1.30-1.30] | 30.1 [30.1-30.1] | - | - |
| private | gtkimg | patched | 3 | 3.56 [3.55-3.57] | 0.14 [0.12-0.15] | 3.41 [3.40-3.42] | 82.7 [75.0-87.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 1.30 [1.30-1.30] | 30.1 [30.1-30.1] | - | - |
| private | browser | stock | 3 | 1.04 [1.02-1.05] | 0.11 [0.10-0.12] | 0.93 [0.92-0.95] | 40.7 [38.0-43.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 9.0 [9.0-9.0] | 36.37 [36.10-36.80] | 21.5 [21.4-21.5] | - | - |
| private | browser | patched | 3 | 1.07 [1.07-1.07] | 0.10 [0.10-0.10] | 0.97 [0.97-0.97] | 39.3 [39.0-40.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 36.40 [36.40-36.40] | 21.5 [21.4-21.5] | - | - |

## Verdicts

- **e2e / idle**: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a; dom0 Xorg no clear difference (-100%, ranges overlap or change < 10%); qubes-guid no clear difference (+100%, ranges overlap or change < 10%).
- **e2e / term**: runs ok (3+3 valid windows); same work ok (terminal CPU 0.70% vs 0.73%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -34%); Xorg kernel time LOWER (ranges do not overlap, -95%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (+4%, ranges overlap or change < 10%).
- **e2e / gtkimg**: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -45%); Xorg kernel time LOWER (ranges do not overlap, -94%); dom0 Xorg no clear difference (+3%, ranges overlap or change < 10%); qubes-guid no clear difference (+15%, ranges overlap or change < 10%).
- **e2e / browser**: runs ok (3+3 valid windows); same work ok (fps 21.4 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (-0%, ranges overlap or change < 10%); Xorg kernel time LOWER (ranges do not overlap, -19%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (-1%, ranges overlap or change < 10%).
- **private / idle**: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a.
- **private / term**: runs ok (3+3 valid windows); same work ok (terminal CPU 0.67% vs 0.67%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -42%); Xorg kernel time LOWER (ranges do not overlap, -97%).
- **private / gtkimg**: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, -0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -51%); Xorg kernel time LOWER (ranges do not overlap, -95%).
- **private / browser**: runs ok (3+3 valid windows); same work ok (fps 21.5 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (+3%, ranges overlap or change < 10%); Xorg kernel time no clear difference (-8%, ranges overlap or change < 10%).

## Headline (TEST-PLAN.md, section "Claim")

- SPEED-UP NOT CLAIMED: the patched driver used less qube Xorg CPU for the terminal load (-34%), with the same work and no transient grants seen, but the claim rule also needs a passing window check and the window check is FAIL.
- Possible regressions: none flagged.

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **FAIL**
- PASS normal (resized, remapped, client pixmap at 110,110): patched (8,8)=11aa33 (110,110)=3355ff (260,170)=11aa33 (512,332)=11aa33; stock identical
- PASS ARGB depth 32 (resized): patched (8,8)=2266cc (110,110)=2266cc (150,110)=2266cc (292,212)=2266cc; stock identical
- FAIL override-redirect (resized): patched (8,8)=000000 (110,110)=000000 (120,70)=000000 (232,132)=000000; stock identical
- PASS shaped: patched (8,8)=9933cc (110,110)=9933cc (120,80)=9933cc (232,152)=ffffff; stock identical
- PASS tray icon (GTK status icon): patched ['ff0000 x242,ffc1c1 x242']; stock ['ff0000 x242,ffc1c1 x242']
- PASS dom0-resized terminal shows content: distinct colours patched [415], stock [415]
- PASS no window-dump errors, agent alive (stock): granted mappings: 78, pages 818, by size (pages:count) [(1, 70), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]; error counters [0, 0, 0, 0, 0]
- PASS no window-dump errors, agent alive (patched): granted mappings: 8, pages 732, by size (pages:count) [(1, 2), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]; error counters [0, 0, 0, 0, 0]
- Qube grants with stock: granted mappings: 78, pages 818, by size (pages:count) [(1, 70), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]
- Qube grants with patched: granted mappings: 8, pages 732, by size (pages:count) [(1, 2), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]

## Restore

- RESTORED unmounted=1 xorg_pid=40357 loaded_sha256=ef2ccd62454a73550f2802d4923d71a96f9d1ad8c322716171d95d637f14ac9f == rpm digest
