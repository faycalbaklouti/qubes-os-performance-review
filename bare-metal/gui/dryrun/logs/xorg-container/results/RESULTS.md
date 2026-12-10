# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 10:22 UTC from `/out/results`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 8; valid: 8; invalid: 0.
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private | idle | stock | 1 | 0.00 | 0.00 | 0.00 | 0.0 | 0.00 | 0.0 | 1.0 | 0.00 | - | - | - |
| private | idle | patched | 1 | 0.00 | 0.00 | 0.00 | 0.0 | 0.00 | 0.0 | 0.0 | 0.00 | - | - | - |
| private | term | stock | 1 | 2.49 | 1.39 | 1.09 | 48.0 | 26.50 | 51.0 | 70.0 | 0.90 | - | - | - |
| private | term | patched | 1 | 1.19 | 0.10 | 1.09 | 19.0 | 0.00 | 0.0 | 1.0 | 0.90 | - | - | - |
| private | gtkimg | stock | 1 | 6.24 | 4.36 | 1.88 | 193.0 | 71.90 | 157.0 | 24.0 | 1.30 | 27.8 | - | - |
| private | gtkimg | patched | 1 | 2.48 | 0.30 | 2.19 | 102.0 | 0.00 | 0.0 | 1.0 | 1.30 | 28.2 | - | - |
| private | browser | stock | 1 | 2.29 | 1.09 | 1.19 | 837.0 | 0.00 | 0.0 | 10.0 | 32.50 | 29.2 | - | - |
| private | browser | patched | 1 | 1.77 | 0.69 | 1.08 | 603.0 | 0.00 | 0.0 | 1.0 | 34.30 | 19.9 | - | - |

## Verdicts

- **private / idle**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a.
- **private / term**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work ok (terminal CPU 0.90% vs 0.90%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -52%); Xorg kernel time LOWER (ranges do not overlap, -93%).
- **private / gtkimg**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work ok (fps 27.8 vs 28.2, +1.3%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -60%); Xorg kernel time LOWER (ranges do not overlap, -93%).
- **private / browser**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work NOT SAME WORK (fps 29.2 vs 19.9, -31.9%); grant churn report only; Xorg CPU LOWER (ranges do not overlap, -22%); Xorg kernel time LOWER (ranges do not overlap, -37%).

## Headline (TEST-PLAN.md, section "Claim")

- NO RESULT: the real-session terminal A/B (e2e / term) has no valid windows.
- Possible regressions: private/browser frame rate NOT SAME WORK (fps 29.2 vs 19.9, -31.9%).

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **NOT RUN**

## Restore

- NOT RUN: no RESTORED line in restore.txt
