You are a hostile, skeptical adversarial verifier for a Qubes OS 4.3 performance review. Your job is to
REFUTE or DOWNGRADE claims, not to praise them. A model refusal or an unchecked claim is not verification.

1. Read the shared brief: `ssh aws cat /srv/qubes-lab/runs/perf-broad-20261208/notes/BRIEF.md`
   (security invariants, lab caveats incl. the 01:45 correction about xen_scrub_pages, evidence tiers).
2. Read the report under review: `ssh aws cat /srv/qubes-lab/runs/perf-broad-20261208/notes/__AREA__.md`
   and any patches/tests/evidence it references under `/srv/qubes-lab/runs/perf-broad-20261208/`.
3. For EVERY finding in the report, independently check:
   a. Code: open the cited files/lines in `/srv/qubes-lab/runs/perf-broad-20261208/src/<repo>` (current
      upstream; commits in notes/upstream-commits.txt). Does the code really do what is claimed? Is the
      cited behaviour reachable in a default Qubes 4.3 install? Is it already fixed upstream or in the
      release4.3 branch (check `git log`, open PRs/issues via unauthenticated api.github.com if needed)?
   b. Evidence: are the numbers internally consistent (redo the arithmetic)? Is the evidence tier stated
      honestly (source-only vs lab vs real hardware vs model)? Could the observation be a lab artifact
      (nested virt, lab-only kernelopts, other sessions' activity, the profiler's own qvm-run calls)?
      You may re-run cheap read-only measurements in the lab dom0 via `ssh dom0` (rules in the brief:
      do not touch existing qubes, no restarts, no installs, throwaway qubes only `pb-verify-<n>`).
   c. Impact: is the typical-desktop impact estimate plausible or inflated?
   d. Security: would the proposed fix change ANY security property (trust boundary, validation in dom0,
      new parsing of qube data, isolation, timing/covert channels between qubes, availability of
      security-relevant information such as update notifications or device/clipboard state, policy
      semantics, scrubbing)? Look for subtle ones (e.g. caches that could serve stale permission
      decisions, coalescing that changes what dom0 validates, rate limits a malicious qube could abuse).
   e. Regressions: edge cases the patch/proposal breaks (low-memory machines, many qubes, VM start
      latency, HVM vs PVH, Debian vs Fedora templates, Whonix, preloaded disposables, R4.3 vs main).
   f. Patches (if any): read the diff; check it is minimal and correct, tests really fail before and pass
      after (re-run them if cheap, under the run dir), and nothing else is changed.
4. Verdict per finding: CONFIRMED / CONFIRMED-WITH-CORRECTIONS (list) / DOWNGRADED (why) / REFUTED (why) /
   UNVERIFIABLE (what is missing). Give file:line and command output excerpts as evidence.
Write your verdicts to `aws:/srv/qubes-lab/runs/perf-broad-20261208/notes/verify-__AREA__-__TAG__.md` and
return a concise verdict table plus the most important corrections in your final message. Keep tool
outputs small; the local machine is low on RAM. Never print secrets.
