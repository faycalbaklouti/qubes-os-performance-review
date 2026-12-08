# vmupdate: accept only finite progress values, and print only the progress bar that changed

Draft PR for QubesOS/qubes-core-admin-linux, branch `perf/maintenance`, 2 commits, based on `main`
`a2ff2c3b2864`:

1. `8f950ea99284` vmupdate: accept only finite progress values from qubes
2. `d79e5af39588` vmupdate: print only the progress bar that changed

**Merge order:** commit 2 must not be merged without commit 1. On its own it does not crash, because
`int()` is only applied to finite values, but a qube that reports `nan` as its progress would make it
print `<qube> updating nan`.

## Commit 1: accept only finite progress values from qubes

`_collect_stderr()` read a qube's progress with `float()`, which also accepts `nan`, `inf`,
`-Infinity` and `1e999`. Such values were added to the progress bars, which then stayed at `nan`.
`--just-print-progress` printed them as `<qube> updating inf`, and `int(float(...))` in the updater
GUI then raised `OverflowError`. A stderr line of only spaces made the reader fail with `IndexError`.

Now a line counts as progress only if it ends with a finite number, and the value is limited to
0-100. Other lines are passed on as text, like any other line that is not progress. Progress from a
well-behaving agent (`0.00`-`100.00`) is handled as before.

**Behaviour change:** a value above 100 is now limited to 100, and reaching 100 ends progress
parsing for that qube. Before, only exactly 100 ended it, and parsing went on after a value like
250. So a stray stderr line that ends in a number of 100 or more, before the real end, now leaves
that qube's bar at 100%, and its later progress lines are passed on as text. The final status of the
qube is not affected; it comes from the agent's exit code.

Tests (unit tests, `vmupdate/tests/test_qube_connection.py`) run a fake qube through the real
`run_entrypoint()` path:

- `test_progress_from_qube_is_finite_and_limited`: stderr `10.5, nan, inf, -Infinity, 1e999,
  "downloading -inf", -3, 42, 250, 7` gives progress `[10.5, 0.0, 42.0, 100.0]`; the rest is text.
- `test_text_from_qube_is_not_progress`: garbage lines, including a line of spaces, are text.
- `test_progress_from_qube_printed_for_gui`: the same stderr goes through the real `feeding()` and
  `SimpleTerminalBar`; every printed percentage must be finite and between 0 and 100.
- Without the code change: 3 failed (`nan` accepted, `IndexError`, non-finite values printed).
  With it: all vmupdate tests, 48 passed.

## Commit 2: print only the progress bar that changed

With `--just-print-progress`, which the updater GUI and `qubes-dom0-update` use, every progress step
of any qube printed the line of every bar, twice. The agent reports steps of 0.01%, so N qubes could
produce 2 x N x N x 10,000 lines, and the GUI parses each line and queues two GTK updates for it.

Now each bar prints only its own line, and only when its status or its whole percent changes. The
line format is unchanged.

- The GUI uses only the status and `int(percent)` of these lines. An offline comparison of 1500
  random progress traces (1-6 qubes, all final statuses, download-only on and off) found the same
  GUI state after every event, with 1,484,275 lines before and 77,390 after.
- The `<qube> pending None` lines and the empty lines repeated for other bars are gone; nothing reads
  them.
- The caller of `qubes-dom0-update` now gets dom0's progress in steps of 1% instead of 0.01%.
- `TerminalMultiBar` is no longer used and is removed, together with its mock in 7 tests, which now
  run the real printing.
- As a side effect, mypy on `vmupdate` goes from 1 error to none.

Tests: new `test_progress_lines_grow_linearly` (6 qubes x 200 steps, at most 6 x 202 lines, one line
per whole percent per qube). Without the code change it fails with `14436 <= 1212`. With it: all
vmupdate tests, 49 passed. black (`-l80`) is clean, and pylint gives the same messages as on `main`.

## Measurements (microbenchmark only, not measured in the real dom0 GUI)

Intel Xeon 6975P-C, with 8 producer processes feeding the real `feeding()`, 10,000 steps per qube.
That is the most the agent can send, so these numbers are an upper bound; typical updates send
fewer steps:

| | Before | After |
|---|---|---|
| lines printed for the GUI | 1,280,192 (27.9 MB) | 816 (17 KB) |
| `feeding()` CPU in `qubes-vm-update` | 3.55 s | 1.46 s |
| GUI CPU to consume those lines (GTK3 TreeView replay of `handle_err_line` under Xvfb, one core) | 31.67 s | 0.02 s |

## Security

No security fix is claimed. Qube output is still cut to the same line and byte limits and sanitized
before it is parsed. Commit 1 only refuses more, and commit 2 changes formatting between two dom0
processes. Update results and final statuses are unchanged.

## Notes

- `release4.3`: does not apply, because the code there is older. The same issues exist there:
  `float(line)` accepts `nan`/`inf`, and `TerminalMultiBar` prints every bar on every step. A manual
  backport is needed and was not made.
