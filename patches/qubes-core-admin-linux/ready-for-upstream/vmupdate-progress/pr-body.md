`qubes-vm-update --just-print-progress`, which the updater GUI reads, prints every qube's bar twice per progress value of any qube. Measured on an x86 server CPU (not in a qube) with the GUI's `read_stderrs()`/`handle_err_line()` on a GLib loop fed by the real bars (no GTK window; medians of 5 runs that differ by under 3 MiB): 8 qubes sending 1000 values each at once make it read 128064 lines, queue 256016 idle callbacks and peak at 216 MiB RSS; here 96 lines, 192 callbacks, 49.5 MiB (one of 8 qubes alternating two values 5000 times: 152 vs 53 MiB). Related to QubesOS/qubes-issues#10473 (not a fix); not seen in a real update.

1. `_collect_stderr()` (`vmupdate/qube_connection.py:341-356`) takes the last word of a qube's stderr line as progress if `float()` accepts it, so `nan`, `inf`, `-3` or `250` reach the bars: a bar that got `nan` stays at `nan`, and `<qube> updating inf` is printed (GUI side: QubesOS/qubes-desktop-linux-manager#363). A line of only spaces raises `IndexError` and the qube's update is reported as failed. The first commit takes only 0-100 as progress, other lines as text; parsing still ends at 100.
2. The second commit prints a bar's own line, same format, only when its status or whole percent changes, not all bars (`TerminalMultiBar.print()`); its `int()` relies on the first commit.

Tested on main a2ff2c3b in a Fedora 45 container set up like CI (not a real dom0):
- Unit tests: the 5 new cases fail on main (`nan`/`inf`/`-3`/`250` taken as progress; `IndexError`; 14436 lines, not 612 or 606; reset bar repeats) and pass here; suite 45 -> 50. black, pylint 10.00/10, mypy: clean.
- Replaying 200 random traces (79840 events) in `handle_err_line()`: rows match main after every event; the total bar, recomputed only on `updating` lines, takes a finished qube's 100 at another qube's next whole percent, not next value.

4.3 has both problems (no `IndexError` there); the commits do not cherry-pick, I can backport.

#212 and #213 already conflict with main in `vmupdate/tests/test_qube_connection.py`, where this adds a test; #213's `_collect_stderr()` change merges cleanly and its test passes. I can rebase.

Written with AI assistance.
