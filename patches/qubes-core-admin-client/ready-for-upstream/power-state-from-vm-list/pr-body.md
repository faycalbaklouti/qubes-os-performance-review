On `connection-established`, `_invalidate_cache_all()` drops every cached power state (`qubesadmin/app.py:904`), and `VMCollection` uses the `state=` field of the `admin.vm.List` reply only for objects created after it (`get_blind()`, `qubesadmin/app.py:129-146`). qvm-start-daemon (`qubesadmin/tools/qvm_start_daemon.py:948`) and the domains widget (`refresh_all()` in qui-domains) then read every qube's power state, one `admin.vm.CurrentState` call each. Both list the qubes before their events connection opens, so this happens at every start and after every qubesd restart.

This fills the power state of existing objects from the same reply, but only where none is cached: an event-maintained value can be ahead of the reply (`domain-pre-shutdown` sets "Halting" while qubesd still reports "Running"). qubesd fills `state=` and the `admin.vm.CurrentState` reply from the same `get_power_state()`.

Evidence:
- Unit tests: `test_013_refresh_fills_power_state_cache` fails on main (unexpected `admin.vm.CurrentState`) and passes here; `test_014_refresh_keeps_cached_power_state` turns red if the fill overwrites a cached value; `test_015_refresh_without_state_keeps_cache_empty` checks that a reply without `state=` leaves the cache empty (the next read asks qubesd, as before). CI test job and pylint: no new failures.
- Call counts with the real handlers and qubesadmin's mock app (20 qubes), per `connection-established`: qvm-start-daemon 19 -> 0 `admin.vm.CurrentState` calls (39 -> 20 calls in total), qui-domains (desktop-linux-manager main) 20 -> 0 (41 -> 21), with the same GUI daemons started and the same menu rows shown. Qube Manager resets the cache itself before re-reading, so it is unchanged.

4.3 makes the same calls, but this does not apply there (`VMCollection` differs, and 4.3 lacks the power events of 6543311); a port would follow a backport of that.

Draft #445 rewrites `refresh_cache()`, so the two conflict there. #445 does not fill existing objects either; on top of it this is a 7-line change (tried, both test sets pass). I can rebase if #445 lands first, or offer those lines there, as you prefer.

Written with AI assistance.
