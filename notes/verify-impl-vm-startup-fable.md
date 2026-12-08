# Adversarial verification of `notes/impl-vm-startup.md` (verifier: fable)

Reviewed: `notes/impl-vm-startup.md`, the four `perf/vm-startup` branches under `impl/vm-startup/`, the exported
patches under `patches/<repo>/` and `patches/linux/`, the tests and `evidence/`. Date: 2026-12-08.
Everything I wrote is under `verify-impl-vm-startup-fable/` (tests, lab log, kernel single files, a bare
`qubes-core-qrexec` clone, 3.2 MB). Nothing was pushed, no issue/PR opened, nobody contacted.

## Verdict table

| # | Fix | Verdict | Short reason |
|---|---|---|---|
| 1 | core-agent `56a3981`: drop `daemon-reload` from `mount-dirs.sh` | **CONFIRMED** | `exit 0` keeps the exit status identical in every branch; tests re-run (4 failed/3 passed → 7 passed); a mutation (removing `exit 0`) is caught by the test; 111 ms real-HW figure re-read from the journal. |
| 2 | gui-agent `541b940`: foreground fork server in `qubes-session` | **CONFIRMED-WITH-CORRECTIONS** (mechanism safe) / **benefit DOWNGRADED to "unproven, and probably negative for preloaded disposables"** | The session cannot hang (source of main = release4.3 = v4.3.15, history back to 2015, real binary re-tested). But the fix changes what `qubes.WaitForSession` means: it now returns before any autostart entry has been launched (my lab run). dom0 pauses a preloaded disposable at exactly that moment, so the session autostart work moves to first use. Not analysed in the report. |
| 3 | desktop-linux-common `6702f5e` + `1a7d03f` | **CONFIRMED-WITH-CORRECTIONS** | Logic holds when driven through the real core-admin `DispVM` code (new test, pre 2-5 calls → post 0; named/toggled disposables still removed). Corrections: the background update comes from the copied `menu-items` feature, not from `property-set:label`; one of the two "3B pre-fail" tests fails only because the method does not exist yet; one theoretical name-reuse race. Side finding (duplicate `provides_network_setter`) confirmed with the real handler registry. |
| 4 | kernel `calibrate_cpu = xen_tsc_khz` | **CONFIRMED as a dry-run only** (with one correction) | Blob hashes and `patch --dry-run` reproduced from git.kernel.org for v7.3.7, v6.18.62, v6.6.44. Never compiled or booted (stated honestly). The "HVM never hits the WARN_ON" sentence is not always true. |

## What I ran myself

| What | Where | Result |
|---|---|---|
| Fix 1 test, script from `573c5c0` vs `56a3981` | AWS, `ca-pre/`, `ca-post/` | pre: 4 failed, 3 passed (`['systemctl daemon-reload'] != []`); post: 7 passed |
| Fix 1 mutation: delete the final `exit 0` | AWS | `test_031_no_systemd_custom_persist` fails (return code check) → the test is meaningful for the exit-status claim |
| Fix 2 harness, 4 variants (my copy of `run.sh`, output in `fix2/`) | AWS | upstream 2 failed/6 passed; prototype-0004 3 failed/5 passed; trap-variant 1 failed/7 passed; fixed 8 passed — same as reported |
| `forkserver-start-modes.sh` with the real `/usr/bin/qrexec-fork-server` (4.3.15), private socket | real hardware (`disp4869`) | A rc 0 in 2.4 ms, socket present, daemon `SigIgn 0x11000`; B stale socket replaced, 2.9 ms; C second instance, first stays alive, 2.5 ms; D missing dir: `bind: No such file or directory`, rc 1 in 1.9 ms, no leftover; E `&`: `0x11006`; F trap variant: `0x11000` — same as reported |
| Extra start cases (mine) | real hardware | unwritable dir `/proc/x.sock`: rc 1 in 4.5 ms; stdin closed: `File descriptor 0 is closed`, rc 125 in 2.3 ms; socket path > 108 chars: rc 0 in 5.7 ms (binds the truncated path); two arguments: usage, rc 1 in 2.2 ms |
| Fix 2 live boot with timestamp marks (baseline, then fix 2 only) | lab, throwaway `pb-verify-1`, 3 boots, removed | see "Fix 2" below; log in `live-lab/lab-run.log` |
| Fix 3 implementer tests, extension from the commit before vs after | AWS, `dlc/run-*` | 3A: 3 failed, 3 passed → 6 passed (full 26 passed); 3B: 2 failed, 6 passed → 8 passed (full 28 passed) |
| Fix 3 through real `qubes.vm.dispvm.DispVM` (`test_real_events.py`, mine) | AWS, core-admin `73933dd` with mocked storage/libvirt | see "Fix 3" below; also run against the release4.3 cherry-picks |
| Handler registry check (`reg.py`, mine) | AWS | `property-set:provides_network -> []` on upstream `992d022` |
| Fix 4 dry-run from freshly fetched kernel.org files | AWS, `k/` | exact on all three tags |
| `git patch-id` of every exported patch vs its commit | AWS | all six identical; branches are 1-2 commits ahead of `origin/main`, clean |

## Fix 1 — `mount-dirs.sh` without `daemon-reload`: CONFIRMED

* Semantics of the replaced line (`vm-systemd/mount-dirs.sh:50`, script has `set -e`):
  `under_systemd && systemctl daemon-reload || exit 0` ends with status 0 in all three cases (reload ok →
  list status 0; reload fails → `exit 0`; not systemd → `exit 0`). The new `exit 0` is therefore identical in
  exit status. It must stay: without it a sysvinit custom-persist boot ends with the status of
  `under_systemd && disable_persistent_usrlocal` (1), and `vm-init.d/qubes-core-early:25` prints
  success/failure from it. My mutation test shows the new test catches that.
* Under systemd the unit is `Type=oneshot`, `Before=local-fs.target rw.mount usr-local.mount home.mount`
  (`vm-systemd/qubes-mount-dirs.service`); `home.mount:2` and `usr-local.mount:2` carry
  `ConditionPathExists=!/var/run/qubes/disable_persistent_*`; the functions only `touch` flag files
  (`init/functions:290-298`). Conditions are evaluated at unit start, so no reload is needed.
* Nothing the reload could have picked up: at that point `/usr/local` is not yet mounted from `/rw` (line 45 only
  mounts it without systemd), bind-dirs has not run, and the only other writer of unit state before it,
  `vm-systemd/setup-minimal-vm:38-39`, does its own reload. `grep daemon-reload` over the tree: only those two.
* Real hardware (`sudo journalctl -b`, this disposable, n=1): `21:53:25.852479 Reload requested from client PID 437
  ('systemctl') (unit qubes-mount-dirs.service)` → `21:53:25.964173 Reloading finished in 111 ms`; the service ran
  from .663 to .980, so the reload is about a third of it. The figure is one boot on one machine.
* Not verified by me: Debian/Whonix templates (the implementer says the same). Residual risk as stated (a user
  unit linked from `/rw/config` and started from `rc.local` without its own reload).
* Security: qube-internal, no dom0 change; custom-persist keeps disabling the mounts (test + implementer's boot).

## Fix 2 — foreground fork server: mechanism CONFIRMED, benefit claim needs correction

### (a) Can the session hang? No — confirmed from source and on the real binary

`qubes-core-qrexec` `agent/qrexec-fork-server.c` (main `af10573`), `main()`:
`setup_logging()` (`:114`; `libqrexec/log.c:83-97`: three `fcntl(F_GETFD)`, `setvbuf`, `errx` if a standard fd is
closed) → `asprintf` of the socket path from `getenv("USER")` (`:120`) → `get_server_socket()` (`:129`;
`libqrexec/unix-server.c:32-61`: `unlink`, `socket`, `bind`, `listen`, each failure `exit(1)`) → `fork()` (`:131`),
parent `exit(0)` (`:138`), fork failure `exit(1)`. There is no PAM, no qubesdb, no vchan and no read from any fd
before the fork; libvchan is first used after `accept()`.

* release4.3 / what real qubes run: `git describe release4.3` = `v4.3.15`. `main()` is byte-identical between
  `release4.3` and `main` (same md5 of the function), `libqrexec/unix-server.c` identical; the only differences in
  the two files are `handle_new_process(..., cmd, cmdline)` and the `errx` exit-code constant.
* History: "fork into background" is present in `v4.1.0`, `v4.2.0`, `v4.3.0`, in the repository's first commit
  (`64b46be`, 2018) and in the original 2015 file in qubes-core-agent-linux (`release4.0`
  `qrexec/qrexec-fork-server.c:97-110`, first commit `700c240d`, 2015-02-17). No released fork server stays in
  the foreground.
* Missing socket directory, unwritable directory, closed stdin, stale socket, live socket, over-long path, wrong
  arguments: all return in 2-6 ms on real hardware (table above). In my loaded nested lab boot the foreground call
  took 0.139 s (`session-target-started` → `forkserver-returned`).
* Caveat the report does not state: the daemon keeps the caller's stdout/stderr open. `qubes-session` calls it
  plainly, which is fine, but anything that captures its output would wait until the daemon exits (I hit this
  myself with `... 2>&1 | cut`). Nobody should later wrap that line in `$(...)` or a pipe.
* The stated coupling (a future fork server that does not fork would block the session before autostart) is real
  and correctly disclosed.

### (b) Environment, session, signals: confirmed on real hardware (today's path) and in the lab (fixed path)

Read from `/proc` on `disp4869` (gui-agent 4.3.21, qrexec 4.3.15):

```
pid 978 qrexec-fork-ser ppid=1 sid=834 pgid=834  SigIgn 0000000001011000  fd0 -> /dev/null  fd1,2 -> ~/.xsession-errors
        cgroup 0::/user.slice/user-1000.slice/session-2.scope   unconfined_u:unconfined_r:unconfined_t:s0-s0:c0.c1023
pid 834 qubes-session   sid=834 pgid=834                         fd0 -> /dev/null  fd1,2 -> ~/.xsession-errors   same cgroup, same context
/usr/bin/qrexec-fork-server and /usr/bin/qubes-session: system_u:object_r:bin_t:s0 (no domain transition)
variables only in the fork server, compared with qubes-session's initial environment:
        GIO_LAUNCHED_DESKTOP_FILE_PID QUBES_ENV_SOURCED UPDTYPE VMTYPE _
```

* Today the fork server already shares session id, process group, cgroup (logind session scope), SELinux context
  and stdin/stdout/stderr with `qubes-session`; started directly from it, all of these are the same by
  construction. `QUBES_ENV_SOURCED`, `VMTYPE`, `UPDTYPE` are exported at `qubes-session:42-52`, before the new line
  67, and nothing is exported between line 67 and the autostart call. The only variable lost is
  `GIO_LAUNCHED_DESKTOP_FILE_PID`. DBUS/XDG variables unchanged. **Confirmed.**
* SIGXFSZ claim: **confirmed**. Today's daemon has `SigIgn 0x1011000` (SIGPIPE, SIGCHLD, SIGXFSZ) on real hardware
  and in my lab baseline boot; with the fix `0x11000` (lab, mine). Python sets SIGPIPE and SIGXFSZ to ignored at
  start-up (checked: `signal.getsignal(SIGXFSZ) == SIG_IGN`), GLib's spawn does not reset them, and `do_exec()`
  only resets SIGCHLD and SIGPIPE (`qrexec-fork-server.c:44-45`).
  **Correction of scope:** "commands start with nothing ignored" holds for commands run directly by the fork
  server (`qvm-run`, `qubes.VMShell`). Applications started from the menu go through `qubes.StartApp` →
  `qubes-desktop-run` (Python + Gio) and inherit SIGPIPE and SIGXFSZ ignored from that launcher anyway: on real
  hardware `xfce4-terminal` started by `qubes.StartApp` has `SigIgn 0x1001000`. The fix does not change that.

### (c) `NotShowIn=X-QUBES;` and other desktops: confirmed, with one correction

* `qubes-session-autostart` decides from its arguments (`QUBES X-QUBES X-$VMTYPE X-$UPDTYPE`), not from
  `XDG_CURRENT_DESKTOP` (`app-menu/qubes-session-autostart`, `entry_should_be_started()`), so the entry is skipped
  in every AppVM session. The file has no `OnlyShowIn`, so the `NotShowIn` branch is the one evaluated.
* GuiVM with Xfce: `xfce4-session/xfsm-global.c:282-309` (current master, fetched) compares with the literal
  `XFCE` only → still started. GuiVM with the Qubes i3 package: `qubes-i3-xdg-autostart` (main) matches the literal
  `I3;` only → still started. `qubes-session` hands over to `$XSESSION` before the new line (`:28-37`).
* **Correction:** the report says Qubes sets `XDG_CURRENT_DESKTOP=X-QUBES`. That is what `qubes-gui-runuser.c:416`
  sets, but in Xfce-flavoured templates (the default ones) `appvm-scripts/etc/X11/Xsession.d/60xfce-desktop:14-15`
  overrides it to `XFCE` unless the `guivm` service is set. Real hardware: the session and the fork server have
  `XDG_CURRENT_DESKTOP=XFCE`, `XDG_SESSION_DESKTOP=X-QUBES`. No effect on the fix (see first bullet); it only makes
  the "inherited X-QUBES" caveat apply to GuiVMs and non-Xfce templates. (Unrelated, not examined further: the
  test `[ "$XDG_CURRENT_DESKTOP" = "X-QUBES" ]` at line 29 of the same file comes after that assignment.)
* An admin override of the entry is no longer honoured — the report lists `~/.config/autostart` with
  `Hidden=true`; the same applies to a drop-in in `/etc/qubes/autostart/qubes-qrexec-fork-server.desktop.d/`.

### (d) Most important correction: the fix changes when `qubes.WaitForSession` returns relative to autostart

`qubes.WaitForSession` waits for the fork server socket and then for `systemctl --user is-system-running`
(`qubes-core-qrexec qubes-rpc-base/qubes.WaitForSession`). Until now the socket was created *by* the autostart
program, so the service could not return before `qubes-session-autostart` had finished its imports and reached
that entry. With the fix the socket exists before the autostart program is started.

My lab run (throwaway StandaloneVM `pb-verify-1`, clone of `fedora-44-xfce`, gui-agent 4.3.21, qrexec 4.3.15;
timestamps written by the scripts themselves; boot 1 unmodified logic, boot 2 fix 2 only; **lab, nested, n=1
each: use the ordering, not the durations**):

| event (guest clock, s after the session target mark) | baseline | fix 2 |
|---|---|---|
| fork server call returned | — | +0.139 |
| `qubes-session-autostart` started | +0.001 | +0.139 |
| socket seen by `qubes.WaitForSession` | +1.718 | +0.306 |
| `qubes.WaitForSession` exits | +1.782 | +0.539 |
| `qubes-session-autostart` finished | +2.411 | +6.566 (this boot was slowed by other sessions' qubes) |
| autostart programs already running when `WaitForSession` exited | `qubes-keymap.sh`, `icon-sender`, two `gnome-keyring-daemon`, fork server | **none** — only the fork server and the still-importing autostart program |
| fork server daemons / SigIgn | 1 / `0x1011000` | 1 / `0x11000` |

Real hardware agrees on the gating (journal of `disp4869`, n=1): system start-up finished at 6.58 s, user manager
at about 7.09 s, session target at 8.98 s, socket at 9.48 s. Both `is-system-running` waits were satisfied about
1.9 s before the session target, so the socket is what `WaitForSession` waits for, and with the fix it would have
returned about 0.4-0.5 s earlier than the moment the autostart program launched the fork server entry on that boot.

Consequences the report does not discuss:

1. **Preloaded disposables.** `qubes/vm/dispvm.py:684-730`: dom0 waits for `qubes.WaitForRunningSystem` and
   `qubes.WaitForSession` and then immediately calls `self.pause()`. With the fix a preload is paused before the
   keymap script, icon sender, keyring and the rest of the autostart entries were launched; that work (about 0.5 s
   of Python start-up on the measured real machine, 1.6-2.4 s in the lab) then runs after unpause, at the same
   time as the user's first application — the moment preloading is meant to make fast. For preloads the fix
   moves work from the hidden phase to the visible one. Magnitude **not measured** (needs real hardware with
   preloads; the two vCPUs may hide part of it). The report's impact line covers only freshly booted qubes and
   non-preloaded disposables and its risk list misses this.
2. In every qube the first application can now start before `qubes-keymap.sh` has run (risk 4 in the report
   mentions autostart ordering in general; the window grows from "a few ms inside one loop" to the whole Python
   start-up).
3. The `qubes.WaitForSession right after qvm-start` column (8.16 s baseline, n=1, vs 5.6-6.4 s patched) cannot
   support a speed-up: the patched boots also contained fix 1, and my two boots of one qube gave 8.3 s and 38.0 s
   for that same measurement purely from lab noise.

Net: the ordering result and the safety of the mechanism are confirmed; "up to about 0.5 s on the first
application" is a plausible upper bound for a non-preloaded start on the one machine measured, unproven as a net
gain, and the preload case should be measured on real hardware before this is proposed upstream.

Security: qube-internal; dom0, policy and protocol untouched; same user, session, cgroup, SELinux context.
SIGINT/SIGQUIT stay at default (the earlier prototype's blocker is fixed).

## Fix 3 — app-menu extension: CONFIRMED-WITH-CORRECTIONS

### Driven through the real core-admin classes (new evidence)

The implementer's tests call the handlers directly on mock objects, so they cannot show that the real event
order feeds the new set correctly. `test_real_events.py` reuses core-admin's own `TC_00_DispVM` scaffolding
(real `DispVM`, `AppVM`, event dispatch, real extension registered through `qubes.ext`; storage, libvirt and
`start` mocked; `offline_mode` off) and records every `update_appmenus`/`remove_appmenus` call:

| lifecycle | upstream `992d022` | 3A `6702f5e` | 3A+3B `1a7d03f` |
|---|---|---|---|
| normal disposable, template without `menu-items` | update, remove | remove | none |
| normal disposable, template with `menu-items` | update, update, remove | remove | none |
| preload: create, mark, unmark, remove | remove, update, update, remove | remove, remove | none |
| named DispVM, then `auto_cleanup=True`, removed | remove | remove | **remove** |
| auto-cleanup, switched off, label change, on again, removed | remove | remove | **remove** |
| `del vm.auto_cleanup` (property reset), removed | remove | remove | **remove** |
| stale set entry, name reused by a named DispVM | update, remove | update, remove | **update, remove** |

Same lists with the release4.3 cherry-picks (`3667bff` → `ab9b036`), against core-admin main. The preload case
ends with core-admin's test-framework leak check failing in teardown (my scaffold starts background preload
tasks); the recorded calls are the observation. Not a live qubesd — the report's "not run in a live qubesd"
still stands.

Recorded event order for a new disposable: `property-set:auto_cleanup` (events still disabled, not delivered) →
`domain-init` → `property-set:uuid` → `clone-properties` → feature copies. So `auto_cleanup` is set when
`domain-init` is delivered (`qubesvm.py:1274-1276`, `dispvm.py:1003-1005`), and nothing un-sets it silently:
`clone_properties()` is only called from `DispVM.__init__` with the template's property list, which has no
`auto_cleanup`; `auto_cleanup` is assigned nowhere else in core-admin (`grep`).

### Tracking correctness (focus questions)

* **qubesd restart:** the set is in memory and starts empty; `domain-init` is not delivered for qubes loaded from
  `qubes.xml` (events are enabled only for new qubes), so pre-existing disposables get the removal call as today.
  Safe direction. 3A is stateless.
* **`auto_cleanup` toggled / reset:** `property-set:` and `property-reset:auto_cleanup` both registered (checked
  in the real registry) and both discard the name. Tests above.
* **Template / dispvm property changes:** not relevant to the set; they cannot create menus for an auto-cleanup
  disposable because `qvm-appmenus` itself returns early (`qubesappmenus/__init__.py:305-308`, `:541-544`; same
  lines exist on release4.3 4.3.1 at `:307`, `:518`).
* **Preload `internal` feature:** `mark_preload()` runs after `add_new_vm()`, so the name is already in the set
  when `domain-feature-set:internal` arrives; removal skipped. `use_preload()` deleting it: skipped by 3A.
* **Removal ordering:** `dispvm.py:1129-1130` deletes the qube from the collection and then fires
  `domain-remove-from-disk`; the handler uses `vm.name`, which still works, and discards the name.
* **Can it leave stale menus for a named disposable?** Not through any path I could construct, with one
  theoretical exception: the set is keyed by name. `admin.vm.Remove` (`api/admin.py:1814-1816`) removes the qube
  from the collection and only then awaits `domain-remove-from-disk`, whose handler first awaits pending app-menu
  tasks. If, inside that window, a new auto-cleanup disposable were created with the same name, the old qube's
  menus would be skipped. That needs a named qube called `disp<N>` and a random dispid equal to N in that
  window — not realistic, but it is closed for free by also requiring `is_auto_cleanup_dispvm(vm)` at the three
  skip points (a named qube being removed is never an auto-cleanup disposable). Recommended hardening.
* **Can it skip a needed update?** No: every update skipped by 3A was already a no-op in `qvm-appmenus`
  (`appmenus_update()` → both create functions return early; a `DispVM` has no child qubes), apart from the empty
  per-qube directory and `xdg-desktop-menu forceupdate`.
* Residual, slightly wider than stated: a per-qube directory created for an auto-cleanup disposable by something
  other than the extension (a manual `qvm-appmenus --update/--init/--set-whitelist disp1234`) is no longer removed
  at disposal. No menu entry is involved.

### Corrections

1. **Wrong cause for the background update.** The report (and the earlier review) attribute it to
   `property-set:label` from cloning the label. `clone_properties()` uses `_property_init()` and fires one
   `clone-properties` event, no `property-set:*` (`qubes/__init__.py:782-789`; same in `v4.3.53`). The second
   update comes from `domain-feature-set:menu-items` when the template's features are copied
   (`dispvm.py:412-421`). So "3 → 0" is right for a template that has `menu-items` (the lab journal shows two
   `Updating appmenus for 'disp8320'` lines 6.5 ms apart) and "2 → 0" otherwise; preload "5 → 0" / "4 → 0". The
   fix covers both handlers, so only the explanation is wrong.
2. **"3B: 2 failed → 8/8".** `test_..._dispvm_removed_if_it_may_have_menus` fails before 3B only because
   `on_domain_init` does not exist yet; it is a regression guard, not a behavioural pre-fail. The one behavioural
   pre-fail is `test_..._auto_cleanup_dispvm_not_removed`.
3. The early return added to the `property-set:provides_network` handler is dead code (next point).

### Side finding: duplicate `provides_network_setter` — CONFIRMED

Upstream `qubesappmenusext/__init__.py:167` and `:185` (992d022) define two methods with that name;
`qubes/ext/__init__.py` registers handlers by iterating `cls.__dict__`, which holds only the second. With the
real registry: `property-set:provides_network -> []`, `property-set:guivm -> ['provides_network_setter']`. Same
on release4.3 (`:167`, `:175`), which also has two `on_feature_set_appmenus_dispvm`. Pre-existing, not touched
by the patch; consequence (no menu refresh when `provides_network` changes) not examined.

Security: dom0 change in a cosmetic extension, no new input from qubes, no policy or privilege change. The only
relevant risk is a stale menu entry with an old label colour; the conservative set (unknown → remove) avoids it,
subject to the theoretical race above.

## Fix 4 — kernel patch: dry-run CONFIRMED, no build or boot (as stated)

* Fetched independently from git.kernel.org stable: `arch/x86/xen/time.c` blob `5c782225` (v7.3.7), `96521b18`
  (v6.18.62), `52fa5609` (v6.6.44) — the first two equal the `index` lines of the patches.
  `patch --dry-run -p1`: v7.3.7 patch on v7.3.7 clean; v6.18.62 patch on v6.18.62 clean and on v6.6.44 clean;
  v6.18.62 patch on v7.3.7 with a 3-line offset. Versions match `qubes-linux-kernel/version` (7.3.7) and the
  stubdom `Makefile.vars` (6.18.62 main, 6.6.44 release4.3). No other patch in either Qubes tree touches
  `time.c` or `tsc.c`, so the pristine-tag dry-run is representative. The embedded patch files equal
  `patches/linux/…`; `Patch41` is unused before and applied by `%autopatch`. Mainline 7.4-rc6 still has only
  `calibrate_tsc` at `time.c:572`.
* Code reading (v7.3.7): `xen_tsc_khz()` is not `__init` (`time.c:41`), same type as the hook; with the hook set,
  `determine_cpu_tsc_frequencies(true)` (`tsc.c:1448`) no longer reaches `quick_pit_calibrate()`. The value comes
  from the same pvclock data `calibrate_tsc` already reads at the same point, so no new failure mode in a normal
  boot. Line numbers cited in the report (`1455`, `1345`, `1421`) are correct.
* Cost figure re-read on real hardware (`sudo dmesg`, n=1): `[0.000004] HVMOP_pagetable_dying not supported` →
  `[0.067232] tsc: Fast TSC calibration failed`, 67.2 ms; 67.2 ms / 100 000 reads = 0.67 µs. Not re-measured
  with the patch (no patched kernel exists).
* **WARN_ON / kexec corner, one correction.** Deferred path confirmed (`time.c:630-634`, `smp_hvm.c:24`):
  early calibration runs with native hooks; later `xen_init_time_common()` installs the hook; if `tsc_khz` is
  still 0, `tsc_init()` → `determine_cpu_tsc_frequencies(false)` hits
  `WARN_ON(x86_platform.calibrate_cpu != native_calibrate_cpu)` (`tsc.c:1455`) once and continues as today. The
  report says HVM never gets there because the emulated PIT calibrates early. That holds only when the quick PIT
  calibration succeeds; the report's own lab note says it failed in an HVM guest. In that case an HVM guest
  booted on vCPU ≥ 32 would also warn (and would panic with `panic_on_warn`). Still kexec-only and not a Qubes
  configuration; an upstream version should skip the assignment on the deferred call, as the report suggests.
* Security: guest kernel only; no Xen or dom0 change; no new input.

## Lab and local hygiene

* One throwaway qube `pb-verify-1` (StandaloneVM clone of `fedora-44-xfce`, 400/1500 MB, no netvm), 3 boots
  03:32-03:37 UTC, removed by the script (`removed: yes`); no LV left; vm-pool 29.20 % before, 29.21 % after.
  Only that qube was modified (timestamp lines in its `qubes-session` and `qubes.WaitForSession`, then fix 2).
  dom0: two scripts and a log in `/tmp/pb-verify-fable-ivs/`, removed. No dom0 service, package or other qube
  touched. Other sessions' `pb-*` qubes were running at the same time (explains the slow second boot).
* Real hardware: read-only `/proc`, `journalctl`, `dmesg`; the fork server test used a private socket in my own
  directory; my test daemons were killed by PID and the directory removed.
* AWS: `verify-impl-vm-startup-fable/` only. The implementer's `evidence/` files were not overwritten (I ran a
  copy of `run.sh` with its own output directory).

## Not verified

* Fix 4 compiled or booted; any timing after the change.
* Fix 3 in a live qubesd; real-hardware cost of the removed dom0 calls.
* Fix 2 with preloaded disposables on real hardware (the open question above); Debian, Whonix, GuiVM sessions.
* Fix 1 on Debian/Whonix templates.
