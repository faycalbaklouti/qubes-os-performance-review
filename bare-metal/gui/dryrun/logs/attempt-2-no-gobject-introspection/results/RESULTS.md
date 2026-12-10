# Bare-metal A/B: dummyqbs, grant-share only window backing pixmaps

Generated 2026-12-10 10:13 UTC from `/out/results`. Values are mean [min-max] over valid windows; CPU is % of one CPU from Xorg clock ticks. Pass/fail rules: TEST-PLAN.md.

## Run validity

- Windows parsed: 8; valid: 6; invalid: 2.
- Invalid `private-gtkimg-1-stock`: window script failed; no measurement; no frame counter.
- Invalid `private-gtkimg-1-patched`: window script failed; no measurement; no frame counter.
- Loaded driver sha256 per variant: patched ad6637bde54cac1c, stock 960ee30188c71c10; one hash per variant and different variants: yes.

## A/B table

| Mode | Workload | Variant | n | Xorg CPU % | Xorg kernel % | Xorg user % | Xorg ctx sw/s | grant churn MB/s | new grant maps | live grant maps | workload CPU % | fps | dom0 Xorg % | qubes-guid % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private | idle | stock | 1 | 0.00 | 0.00 | 0.00 | 0.0 | 0.00 | 0.0 | 1.0 | 0.00 | - | - | - |
| private | idle | patched | 1 | 0.00 | 0.00 | 0.00 | 0.0 | 0.00 | 0.0 | 0.0 | 0.00 | - | - | - |
| private | term | stock | 1 | 2.57 | 1.48 | 1.09 | 24.0 | 27.60 | 22.0 | 70.0 | 0.80 | - | - | - |
| private | term | patched | 1 | 1.20 | 0.10 | 1.10 | 17.0 | 0.00 | 0.0 | 1.0 | 0.80 | - | - | - |
| private | browser | stock | 1 | 2.25 | 1.08 | 1.18 | 735.0 | 0.00 | 0.0 | 10.0 | 26.50 | 23.0 | - | - |
| private | browser | patched | 1 | 1.94 | 0.68 | 1.26 | 681.0 | 0.00 | 0.0 | 1.0 | 39.60 | 21.5 | - | - |

## Verdicts

- **private / idle**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a.
- **private / term**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work ok (terminal CPU 0.80% vs 0.80%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -53%); Xorg kernel time LOWER (ranges do not overlap, -93%).
- **private / browser**: runs INSUFFICIENT (1 stock, 1 patched valid windows; need 3 each); same work NOT SAME WORK (fps 23.0 vs 21.5, -6.7%); grant churn report only; Xorg CPU LOWER (ranges do not overlap, -14%); Xorg kernel time LOWER (ranges do not overlap, -37%).

## Headline (TEST-PLAN.md, section "Claim")

- NO RESULT: the real-session terminal A/B (e2e / term) has no valid windows.
- Possible regressions: private/browser frame rate NOT SAME WORK (fps 23.0 vs 21.5, -6.7%).

## Functional check of window kinds (real session, dom0 pixels)

- Verdict: **NOT RUN**

## Restore

- NOT RUN: no RESTORED line in restore.txt
