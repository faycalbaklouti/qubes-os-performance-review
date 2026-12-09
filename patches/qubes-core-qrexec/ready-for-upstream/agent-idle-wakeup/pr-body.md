`qrexec-agent`'s main loop passes a fixed 1 s timeout to `ppoll()`, so an idle agent wakes up once per second in every running qube. The only timed work in that loop is closing incomplete trigger requests after `TRIGGER_CLIENT_TIMEOUT`; everything else is event-driven.

This change:
- `expire_trigger_clients()` returns the time until the next pending trigger request expires; with none pending, `ppoll()` waits without a timeout;
- SIGTERM is blocked outside `ppoll()`, like SIGCHLD, so one arriving just before `ppoll()` does not wait for the next event; as `ppoll()` delivers signals only when no fd is ready, the loop condition also checks `sigpending()`;
- the process forked by `handle_new_process()` unblocks SIGTERM again, so the processes the agent starts keep their signal masks.

Evidence:
- Unit tests: 3 new tests in `qrexec/tests/socket/agent.py`. On main, `test_no_wakeups_when_idle` fails (2 or 3 context switches in 3 s of idling, expected 0). `test_sigterm_while_busy` and `test_data_process_sigterm_not_blocked` pass on main and fail in every run when the `sigpending()` check (30/30, also pinned to one CPU core) or the unblock (10/10) is removed. `./run-tests` and `USE_ASAN=1 ./run-tests`: 407 passed; black and pylint as in CI: clean. Some existing tests sometimes fail with `BrokenPipeError`, on main too, at a similar rate.
- Measured on an x86 server CPU (not in a qube), socket-vchan build, idle agent, 6 alternating 60 s windows each: main 59-61 main-thread context switches per minute (median 59.5), this change 0 in every window.
- In a Fedora 44 qube on nested Qubes 4.3 (real Xen), with this change on qrexec 4.3.15, the idle agent waits in `ppoll()` without a timeout: 0 main-thread context switches per 60 s in 3 windows (stock: 60-64 in 4). 200 `qvm-run` and 200 refused `qrexec-client-vm` calls end as with stock (some allowed ones hung with either agent, in dom0's data-vchan connect). SIGTERM stops it (3 restarts, 1 shutdown).

4.3: `release4.3` has the same timeout; the commit cherry-picks cleanly and the new tests pass there.

#252, #255 and #257 change the same files; `git merge-tree` shows no conflict. Happy to rebase.

Written with AI assistance.
