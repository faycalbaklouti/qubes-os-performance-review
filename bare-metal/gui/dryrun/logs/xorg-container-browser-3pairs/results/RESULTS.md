# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 10:27 UTC from `/out/results`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 6; valid: 6; invalid: 0.
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private | browser | stock | 3 | 2.55 [2.38-2.89] | 1.43 [1.29-1.50] | 1.13 [0.90-1.39] | 764.0 [662.0-828.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 10.0 [10.0-10.0] | 36.10 [34.70-38.60] | 28.1 [25.1-31.4] | - | - |
| private | browser | patched | 3 | 2.49 [2.39-2.59] | 1.43 [1.29-1.50] | 1.06 [1.00-1.10] | 715.7 [696.0-737.0] | 0.00 [0.00-0.00] | 0.0 [0.0-0.0] | 1.0 [1.0-1.0] | 29.10 [28.80-29.50] | 28.6 [26.0-30.3] | - | - |

## Verdicts

- **private / browser**: runs ok (3+3 valid windows); same work ok (fps 28.1 vs 28.6, +1.7%); grant churn report only; Xorg CPU no clear difference (-2%, ranges overlap or change < 10%); Xorg kernel time no clear difference (+0%, ranges overlap or change < 10%).

## Headline (TEST-PLAN.md, section "Claim")

- NO RESULT: the real-session terminal A/B (e2e / term) has no valid windows.
- Possible regressions: none flagged.

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **NOT RUN**

## Restore

- NOT RUN: no RESTORED line in restore.txt
