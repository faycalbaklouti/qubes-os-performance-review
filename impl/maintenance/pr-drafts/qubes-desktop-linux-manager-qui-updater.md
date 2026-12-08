# qui-updater: ignore progress values that are not finite numbers

Draft PR for QubesOS/qubes-desktop-linux-manager, branch `perf/maintenance`, 1 commit
(`549e2d6b6944`), based on `main` `969aa382ccab`.

## What is wrong

`ProgressPage.handle_err_line()` converts the progress printed by `qubes-vm-update` with
`int(float(info))` and catches only `ValueError`. For `inf` (or `1e999`), `int()` raises
`OverflowError` instead. That ends the coroutine that reads `qubes-vm-update`'s stderr, so the
progress and final statuses after that line are not handled. This last part was read from the code,
not run in the real GUI. `qubes-vm-update` prints such a value when a qube reports it as its update
progress; the core-admin-linux PR "vmupdate: accept only finite progress values from qubes" stops
that. This PR keeps the GUI safe with an older `qubes-vm-update`.

## What this changes

Progress values that are not finite are ignored, and the others are limited to 0-100 before
`int()`. Values between 0 and 100 are handled as before.

## Tests (unit tests)

New `test_handle_err_line_progress_values` feeds `42.7, nan, inf, -Infinity, 1e999, garbage, 250,
-3` for one row through the real `handle_err_line()`. The expected progress after each line is
42, 42, 42, 42, 42, 42, 100, 0.

On current `main` (`969aa382ccab`):

- without the code change: `OverflowError: cannot convert float infinity to integer`, 1 failed and
  91 passed in `qui/updater/tests`;
- with it: 92 passed. black (`-l88`) is clean.

## Security

No security impact is claimed. This is a robustness fix.

## Notes

- `release4.3` has the same `int(float(info))` with only `except ValueError`, but the patch does not
  apply because the file there is older. A manual backport would be a few lines and was not made.
