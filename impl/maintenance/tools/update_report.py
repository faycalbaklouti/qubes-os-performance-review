#!/usr/bin/python3
"""Update notes/impl-maintenance.md for the final review round."""
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as f:
    text = f.read()


def sub(old, new, count=1):
    global text
    assert text.count(old) == count, (old, text.count(old))
    text = text.replace(old, new)


# new hashes (full first, then the short forms)
sub("38be5723a13f6dabeecd15c0a14161a2b41325b3", "8f950ea992847be04ef548958ee0904786f62adc")
sub("cd5dd0a7b8a5ba7a4c5765417f638dc860967fa0", "d79e5af39588e8069782d39973581ffa2b2a2b03")
sub("8cbbf07a09d43e3118558aa9e24f25f78c153b55", "549e2d6b6944acaae10c4f8fcf9f7f4f9f2735db")
sub("`38be5723a13f`", "`8f950ea99284`")
sub("`cd5dd0a7b8a5`", "`d79e5af39588`")
sub("`8cbbf07a09d4`", "`549e2d6b6944`")

sub("| 1 failure (`OverflowError`) / 89 passed |",
    "| 1 failure (`OverflowError`) / 89 passed (92 after the rebase onto current `main`) |")
sub("desktop-linux-manager `61f1abeab488`). Each commit",
    "desktop-linux-manager `61f1abeab488`, rebased onto `969aa382ccab` in the final round; see the\n"
    "changelog). Each commit")
sub("89 passed (upstream 88). black -l88 clean, pylint messages unchanged.",
    "89 passed (upstream 88). black -l88 clean, pylint messages unchanged. After the rebase onto\n"
    "`969aa382ccab`: without the code change 1 failed (`OverflowError`), 91 passed; with it 92 passed.")

text = text.rstrip("\n") + """

---

## Changelog

### 2026-12-08, final review round (wording only, no code change)

Final reviews: `notes/verify-impl-maintenance-dom0-desktop-fable.md` and
`notes/verify-impl-maintenance-dom0-desktop-gemini.md`. Both say: ship all five commits as draft
PRs.

- **core-admin-linux, commit messages amended.** The trees are identical to before (0 diff lines),
  and the vmupdate tests on the new commits give 49 passed.
  - `38be5723a13f` became `8f950ea99284` ("vmupdate: accept only finite progress values from
    qubes"). The message now states the behaviour change Fable found: a value above 100 is limited
    to 100, and reaching 100 ends progress parsing for that qube (upstream kept parsing). A stray
    stderr line that ends in a number of 100 or more therefore leaves that qube's bar at 100%. The
    final status is not affected, because it comes from the agent's exit code.
  - `cd5dd0a7b8a5` became `d79e5af39588` ("vmupdate: print only the progress bar that changed").
    The message now says it must not be merged without the previous commit: on its own it prints
    `<qube> updating nan`.
- **desktop-linux-manager, rebased.** Upstream `main` moved from `61f1abeab488` to `969aa382ccab`
  (16 commits). The rebase had no conflict: `8cbbf07a09d4` became `549e2d6b6944`, with the same
  added and removed lines. Results of `qui/updater/tests` on `969aa382ccab`:
  - unmodified `main`: 91 passed;
  - with only the new test: 1 failed (`OverflowError`), 91 passed;
  - with the fix: 92 passed.
- **core-admin-client and core-admin unchanged.** `93840cc60df0` and `0aa8b8e75026` stay as they
  were; their upstream `main` has not moved.
- **Patches re-exported** to `patches/<repo>/` with the same file names: 3 updated, 2 byte-identical.
  `git am` (without `--3way`) applies all of them onto a fresh `origin/main` of all four
  repositories, and the resulting trees are identical to the branches (0 diff lines).
- **PR description drafts** are in `impl/maintenance/pr-drafts/`: qvm-template, tarwriter, vmupdate
  (both commits, with the merge-order note) and qui-updater. The tarwriter draft says that
  `test_022` patches the name `range` in the module, and offers two alternatives: count the calls
  of a small helper with `mock.patch.object(..., wraps=...)`, or drop the test and keep
  `test_020`/`test_021`.
- **Left as is (cosmetic, from the final review):** `_parse_progress("-0")` returns `-0.0`. The bars
  and the GUI show it as 0.
"""
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
print("updated", len(text), "bytes")
