# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 16:47 UTC from `./results/rerun-ss-off`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 6; valid: 6; invalid: 0.
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| e2e | gtkimg | stock | 3 | 9.89 [9.84-9.91] | 3.42 [3.35-3.47] | 6.47 [6.44-6.49] | 68.0 [66.0-71.0] | 77.40 [77.40-77.40] | 262.3 [255.0-266.0] | 24.3 [24.0-25.0] | 1.63 [1.60-1.70] | 30.1 [30.1-30.1] | 23.63 [23.60-23.67] | 0.46 [0.42-0.50] |
| e2e | gtkimg | patched | 3 | 5.75 [5.72-5.77] | 0.18 [0.17-0.20] | 5.57 [5.54-5.59] | 55.3 [51.0-59.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 1.70 [1.70-1.70] | 30.1 [30.1-30.1] | 23.86 [23.84-23.87] | 0.46 [0.45-0.47] |

## Verdicts

- **e2e / gtkimg**: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -42%); Xorg kernel time LOWER (ranges do not overlap, -95%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (+1%, ranges overlap or change < 10%).

## Headline (TEST-PLAN.md, section "Claim")

- NO RESULT: the real-session terminal A/B (e2e / term) has no valid windows.
- Possible regressions: none flagged.

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **PASS**
- PASS normal (resized, remapped, client pixmap at 110,110): patched (8,8)=11aa33 (110,110)=3355ff (260,170)=11aa33 (512,332)=11aa33; stock identical
- PASS ARGB depth 32 (resized): patched (8,8)=2266cc (110,110)=2266cc (150,110)=2266cc (292,212)=2266cc; stock identical
- PASS override-redirect (resized): patched (8,8)=cc8800 (110,110)=cc8800 (120,70)=cc8800 (232,132)=cc8800; stock identical
- PASS shaped: patched (8,8)=9933cc (110,110)=9933cc (120,80)=9933cc (232,152)=ffffff; stock identical
- PASS tray icon (GTK status icon): patched ['ff0000 x242,ffc1c1 x242']; stock ['ff0000 x242,ffc1c1 x242']
- PASS dom0-resized terminal shows content: distinct colours patched [415], stock [415]
- PASS no window-dump errors, agent alive (stock): granted mappings: 78, pages 818, by size (pages:count) [(1, 70), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]; error counters [0, 0, 0, 0, 0]
- PASS no window-dump errors, agent alive (patched): granted mappings: 8, pages 732, by size (pages:count) [(1, 2), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]; error counters [0, 0, 0, 0, 0]
- Qube grants with stock: granted mappings: 78, pages 818, by size (pages:count) [(1, 70), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]
- Qube grants with patched: granted mappings: 8, pages 732, by size (pages:count) [(1, 2), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (381, 1)]

## Restore

- RESTORED unmounted=1 xorg_pid=3045 loaded_sha256=ef2ccd62454a73550f2802d4923d71a96f9d1ad8c322716171d95d637f14ac9f == rpm digest
