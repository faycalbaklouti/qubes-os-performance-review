# Implementation brief for verified performance fixes (read together with BRIEF.md)

You implement fixes whose problem was found by a reviewer and then checked by two adversarial
verifiers (Fable + Gemini). The verifiers' corrections are binding: read the reviewer report AND both
`notes/verify-<AREA>-*.md` files before writing code. Everything under
`aws:/srv/qubes-lab/runs/perf-broad-20261208/`.

## Code discipline
- Work only in `aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/<TOPIC>/`. Clone from the fresh
  upstream clones in `src/<repo>` (or GitHub) and base every branch on current upstream `main`; then
  check whether it applies to `release4.3` (`git fetch --depth 50 origin release4.3` in your clone) and
  say so.
- One minimal commit per logical fix on branch `perf/<topic>`, upstream code style, commit message in
  the upstream style (component prefix, imperative subject, body that explains the problem and why the
  change is safe). Commit with
  `GIT_MASTER=1 git -c user.name=faycalbaklouti -c user.email=133955468+faycalbaklouti@users.noreply.github.com commit`
  and end the message with the trailer
  `Co-authored-by: sisyphus-dev-ai <sisyphus-dev-ai@users.noreply.github.com>`. No Signed-off-by.
- Tests are mandatory and must be deterministic: show the new test FAILING on unmodified upstream and
  PASSING with the fix (paste both outputs in your report). C: build with
  `-Wall -Wextra -Werror -fsanitize=address,undefined`; Python: pytest in the upstream test layout, and
  run the existing tests of the touched module (all must pass); shell: `bash -n`/`sh -n` plus a
  behavioural test where possible. Never suppress warnings or skip failing tests.
- Export with `git format-patch` to `aws:/srv/qubes-lab/runs/perf-broad-20261208/patches/<repo>/`.
  NEVER write to `/srv/qubes-lab/patches/` (it holds unrelated security patches).
- Do not push anything, do not open PRs/issues, do not contact anyone.

## Evidence discipline
- Keep evidence tiers distinct: unit test, microbenchmark, lab (nested, overloaded: counts only),
  real hardware (this local qube; read-only or small benchmarks under
  `/home/user/qubes-perf1/broad-review/tmp-<topic>/`, deleted afterwards, never in /tmp).
  A passing `patch --dry-run` or compile is NOT a tested fix; say exactly what was run.
- Lab rules from BRIEF.md apply (DISK NOTICE: at most one throwaway qube `pb-<topic>-<n>`, no package
  installs unless essential, remove it right after; never touch other qubes or dom0 configuration).

## Output
Write `aws:/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-<TOPIC>.md`: per fix — the diff summary,
commit hash, exported patch path, pre-fail/post-pass test output, measurements with their tier, the
security argument (which verifier concerns it addresses and how), regression risks, and release4.3
applicability. Return a concise summary.
