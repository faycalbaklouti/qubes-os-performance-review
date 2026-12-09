qvm-appmenus creates no menu entries or icons for a disposable with `auto_cleanup=True` (`qubesappmenus/__init__.py:307` and `:543` return early), but the extension still runs qubes.UpdateAppMenusFor for each such disposable (line numbers on main at 992d022):

- the `domain-create-on-disk` handler awaits an update (`qubesappmenusext/__init__.py:112-114`), so a new disposable is started only after a qvm-appmenus run in the GUI qube;
- the `menu-items` feature copied from the disposable template schedules another update (`:216-223`), using a preloaded disposable one more (`:225-231`).

This PR skips these updates for auto-cleanup disposables, also on label and guivm changes; named disposables and other qubes are handled as before. For such a disposable the skipped run also made an empty `~/.local/share/qubes-appmenus/<name>/` directory, ran `xdg-desktop-menu forceupdate`, and set its `menu-items` from its template's `default-menu-items` if it had none; the app menu shows it with its template's entries. Menu removal is unchanged: `qvm-appmenus --remove` also deletes that directory with anything `qvm-sync-appmenus` stored in it.

Unit tests: 2 new tests deliver the events in core-admin's order to the registered handlers. On main 1 of them fails (4 subtests, e.g. `2 != 0` updates for a disposable, `3 != 0` for a preloaded one); with this PR all 24 tests pass and pylint stays at 10.00/10.
Test with core-admin's DispVM code, main and release4.3 (storage, libvirt and start mocked, not a live system): app-menu calls per disposable 3 -> 1 (2 -> 1 when the template has no menu-items), per preloaded disposable 5 -> 2; a named disposable keeps its 3.
Live check on Qubes 4.3 (dom0 journal, nested test system): a disposable that was started and stopped logged 2 updates and 1 removal before, only the removal with this change; a named disposable logged 3 calls both times.

4.3 is affected too. The extension change cherry-picks cleanly to release4.3, the new tests do not (no extension tests there); I can open a PR for it.
`git merge-tree` shows one conflict with #81, in `create_on_disk()`; happy to rebase on whichever lands first.

Written with AI assistance.
