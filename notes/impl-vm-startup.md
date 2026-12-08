# impl-vm-startup — verified start-up fixes (implementation report, round 2)

Topic `vm-startup`, implementing the corrected findings F3, F1, F2 and F4 of `notes/vm-lifecycle.md`,
with the corrections of `notes/verify-vm-lifecycle-fable.md` and `notes/verify-vm-lifecycle-gemini.md`
applied, then revised after the implementation reviews `notes/verify-impl-vm-startup-fable.md` and
`notes/verify-impl-vm-startup-gemini.md` (changelog below). Work tree:
`aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-startup/` (clones on branch `perf/vm-startup`,
release4.3 cherry-picks in `wt-*-r43`, raw outputs in `evidence/` and `evidence/round2/`, lab scripts and
outputs in `evidence/live-lab/`, harnesses in `tests/`). Nothing was pushed, no PR or issue was opened,
nobody was contacted.

## Changelog

### Round 2 (2026-12-08, after the implementation reviews)

| Fix | Change | Old → new commit (main; release4.3) | Test |
|---|---|---|---|
| 3 (desktop-linux-common) | 3B hardening: removals are skipped only if the qube is an auto-cleanup disposable **and** its name is in the set (new `has_no_appmenus()`), closing Fable's name-reuse race | `1a7d03f` → `0e3479e`; `ab9b036` → `da8eefa` | new `test_000_appmenus_ext_named_dispvm_removed_name_reused`: on the round-1 code `0 != 2` (the named qube's removals were skipped) → passes; module 29 tests OK; pylint 10.00/10 |
| 3 | 3A commit message corrected: the second update comes from the copied `menu-items` feature, not from the label (`clone_properties()` fires no `property-set:*`). Counts corrected: 3 → 0 (template with `menu-items`), 2 → 0 (without); preload 5 → 0 / 4 → 0 | `6702f5e` → `b3fa052` (code unchanged) | `evidence/round2/fix3-lifecycle-counts.txt` |
| 3 (release4.3 only) | auto-cleanup guard added to `on_feature_del_appmenus_dispvm` and to the shadowed `on_feature_set_appmenus_dispvm` (release4.3 lacks main's `template_for_dispvms` guard; Gemini) | `174929e` → `5f5d2ab` | out-of-tree `tests/dlc-r43/test_r43_extension.py`: round-1 backport **2 failed / 3 passed** (`(1, 0) != (0, 0)` for the delete handler; name race) → **5 passed**; release4.3's own 14 tests OK |
| 2 (gui-agent) | code: the comment now says not to capture the server's output (`$(...)`/pipe: the daemon keeps stdout/stderr open, shown on real hardware); commit message: documents that `qubes.WaitForSession` now returns before autostart entries are launched (preloaded disposables), drops "qvm-run of GUI programs" (plain `qvm-run` does not wait for the session) | `541b940` → `c78cad1`; `2832e78` → `64cd05e` | harness unchanged: upstream 2 failed, prototype 3 failed, trap variant 1 failed, fix **8/8** (also with the release4.3 commit) |
| 2 | report: benefit downgraded to unproven; preload caveat; SIGXFSZ scope corrected; `XDG_CURRENT_DESKTOP` statement corrected | — | — |
| 4 (kernel) | the hook is no longer installed on the delayed `xen_hvm_init_time_ops()` call (HVM/PVH guest booting on vCPU ≥ 32 after kexec), so `tsc_init()`'s `WARN_ON` cannot be triggered by the patch (Gemini's suggestion); HVM statement corrected | qubes-linux-kernel `df0a1c1` → `a955075`; stubdom `20eb08d` → `c9790af`; stubdom release4.3 `a077a13` → `84e004d` | `patch --dry-run` on v7.3.7 / v6.18.62 / v6.6.44: all clean; model of the changed functions compiled with stubs (`-Wall -Wextra -Werror -fsanitize=address,undefined`): upstream native/native/native, round 1 xen/xen/xen, round 2 xen/xen/**native** for PV / HVM / HVM-delayed. **Still not built or booted.** |
| 1 (core-agent) | none (confirmed by both reviewers) | `56a3981`; `e1d438f` | unchanged |

**Incident during re-export (reported here as required):** my clean-up of old exports
(`find patches/<repo> -newer … -delete`) also deleted
`patches/qubes-core-agent-linux/vm-idle-0001-Start-the-printer-applet-only-if-the-cups-service-is.patch`, a file
of the **vm-idle** session. I regenerated it from the commit its report names (`5319c39` in
`impl/vm-idle/qubes-core-agent-linux`, only commit of `main..perf/vm-idle`) with
`git format-patch -1 5319c39 --stdout`, the method that reproduces that session's other single-commit
export (`patches/qubes-linux-utils/vm-idle-0001-…`) byte for byte; `git am` of the restored file onto
`5319c39~1` gives the same tree as `5319c39`. Byte identity with the deleted file cannot be proven (no copy
exists); its timestamp is now 03:52 UTC. The vm-idle repository itself was only read. No other foreign file was
touched (the deletion list is in this session's log); later clean-ups delete exact file names only.

### Round 1

First implementation (commits `56a3981`, `541b940`, `6702f5e` + `1a7d03f`, `df0a1c1`, `20eb08d`).

## Summary

| # | Repository (base = upstream `main`, 2026-12-08) | Commit(s) | What changes | Tests (pre-fix → post-fix) | Strongest evidence | release4.3 |
|---|---|---|---|---|---|---|
| 1 | qubes-core-agent-linux `573c5c0` | `56a3981` | `mount-dirs.sh` no longer runs `systemctl daemon-reload` | new `qubesagent/test_mount_dirs.py`: **4 failed / 3 passed → 7 passed**; whole `qubesagent` suite 40 passed, 2 skipped | live lab: 4 boots without reload, same persistent units, custom-persist works; real HW: the reload costs 111 ms (n=1). **Confirmed by both reviewers** | `e1d438f`, 7/7 |
| 2 | qubes-gui-agent-linux `2ff799a` | `c78cad1` | `qubes-session` starts the qrexec fork server itself (foreground, after the graphical target, before autostart); its autostart entry gets `NotShowIn=X-QUBES;` | harness: upstream **2 failed**, prototype 0004 **3 failed**, `trap` variant **1 failed**, fix **8/8** | mechanism safe (source back to 2015, real binary); lab: socket 0.02-0.03 s after the session target instead of 1.35-1.90 s. **Benefit unproven; may make preloaded disposables slower at first use — measure on real hardware first** | `64cd05e`, 8/8 |
| 3 | qubes-desktop-linux-common `992d022` | `b3fa052`, `0e3479e` | qubesd extension: no app-menu update for auto-cleanup disposables (A); no app-menu removal for auto-cleanup disposables known never to have had menus (B) | A **3 failed → 6/6**; B **3 failed → 9/9** (see note on 3B); module 29 OK; pylint 10.00/10 | unit tests; Fable drove the round-1 code through real core-admin `DispVM` events (2-5 calls → 0; named/toggled still removed). Not run in a live qubesd | `5f5d2ab`, `da8eefa` (code + extra guards; out-of-tree test 5/5) |
| 4 | qubes-linux-kernel `44b9a3c` (Linux 7.3.7); qubes-vmm-xen-stubdom-linux `33cfacf` (Linux 6.18.62) | `a955075`; `c9790af` | `calibrate_cpu = xen_tsc_khz` in `xen_init_time_common()` (PV, PVH, HVM), except on the delayed HVM/PVH call | `patch --dry-run` only (+ stub model of the changed functions) | real HW: the removed loop costs 67.2 ms per PVH qube boot (dmesg, n=1) | stubdom 6.6.44: `84e004d`, applies; stable-6.18 / 6.12 `time.c` identical to 6.18.62 |

**Not built, not booted:** fix 4. **Not run in a live qubesd:** fix 3. **Fix 2 must be measured on real
hardware with preloaded disposables before it is proposed upstream.**

Exported patches (`git format-patch`, regenerated in round 2):

```
patches/qubes-core-agent-linux/0001-mount-dirs-do-not-reload-systemd-configuration.patch
patches/qubes-gui-agent-linux/0001-Start-qrexec-fork-server-before-processing-autostart.patch
patches/qubes-desktop-linux-common/0001-Do-not-update-app-menus-of-disposables-removed-on-sh.patch
patches/qubes-desktop-linux-common/0002-Do-not-remove-app-menus-of-disposables-that-never-ha.patch
patches/qubes-linux-kernel/0001-Skip-PIT-based-CPU-frequency-calibration-in-Xen-gues.patch
patches/qubes-vmm-xen-stubdom-linux/0001-Skip-PIT-based-CPU-frequency-calibration-in-the-stub.patch
patches/linux/v7.3.7/0001-x86-xen-Use-the-Xen-provided-TSC-frequency-for-cpu_k.patch   (plain kernel patch)
patches/linux/v6.18.62/0001-x86-xen-Use-the-Xen-provided-TSC-frequency-for-cpu_k.patch (also for 6.6.44)
patches/<repo>/release4.3/...   (core-agent, gui-agent, desktop-linux-common (code only, with the extra
                                 guards), stubdom (message says 6.6.44))
```

## Evidence tiers used

* **unit/harness**: deterministic tests on the AWS host (pytest/unittest, bash harness with stubs).
* **model**: the changed kernel functions compiled against stub declarations to check the control flow;
  not a kernel build.
* **real hardware**: this disposable `disp4869` (Qubes 4.3, Xen 4.19, PVH, kernel 7.3.4, Intel Core
  Ultra 7 270K Plus, core-agent 4.3.48, gui-agent 4.3.21, qrexec 4.3.15): read-only journal/dmesg/`/proc`,
  and small tests of the real `/usr/bin/qrexec-fork-server` binary on a private socket path.
* **lab**: one throwaway StandaloneVM `pb-startup-1` (clone of `fedora-44-xfce`: core-agent 4.3.48,
  gui-agent 4.3.21, qrexec 4.3.15, systemd 259.10, kernel 6.18.64, PVH, no netvm, 400/1500 MB), 7 boots,
  removed afterwards. Nested Xen-in-KVM: **timings are lab only**; counts and orderings are meaningful.
* **dry-run**: `patch --dry-run` of the kernel patches. This is not a tested fix.

---

## Fix 1 — core-agent: drop the obsolete `daemon-reload` from `mount-dirs.sh` (confirmed)

**Commit** `56a3981` "mount-dirs: do not reload systemd configuration" (on `main` `573c5c0`).
**Patch** `patches/qubes-core-agent-linux/0001-mount-dirs-do-not-reload-systemd-configuration.patch`.

**Change** (`vm-systemd/mount-dirs.sh`, last line):

```diff
-under_systemd && systemctl daemon-reload || exit 0
+exit 0
```

`exit 0` stays so the script always exits with 0, as before: without it, a non-systemd boot with
custom-persist would end with the status of `under_systemd && ...` (1), and
`vm-init.d/qubes-core-early:25` checks the status (both reviewers confirmed with a mutation: removing
`exit 0` makes `test_031_no_systemd_custom_persist` fail). The commit message gives the history: the reload
was added by `91d312a` for runtime drop-ins, which `0a8274b` replaced by flag files checked with
`ConditionPathExists=` (evaluated when `home.mount`/`usr-local.mount` start, after this service). No other
code writes unit files or drop-ins before this point (only `network/update-proxy-configs`, later, from
`qubes-misc-post`; `setup-minimal-vm` does its own reload).

**Test** — new `qubesagent/test_mount_dirs.py` (unittest, found by `./run-tests`). It copies the real
script and the real `init/functions` into a temporary directory (absolute paths redirected), puts stubs for
`systemctl`, `mount`, `qubesdb-read`, `qubesdb-multiread`, `setup-rwdev.sh`, `setup-rw.sh` first on `PATH`
that log their calls, and checks the calls and flag files for: systemd AppVM, fully persistent qube,
custom-persist without and with `/home`, non-systemd init with and without custom-persist; plus `bash -n`.

```
PRE (test on unmodified upstream script):
test_000_syntax PASSED / test_010_systemd FAILED / test_011_systemd_fully_persistent FAILED /
test_020_systemd_custom_persist FAILED / test_021_systemd_custom_persist_home FAILED /
test_030_no_systemd PASSED / test_031_no_systemd_custom_persist PASSED
E   AssertionError: Lists differ: ['systemctl daemon-reload'] != []
========================= 4 failed, 3 passed in 0.08s ==========================
POST: ============================== 7 passed in 0.06s ===============================
whole suite (PYTHONPATH=test-packages pytest qubesagent/): 40 passed, 2 skipped
bash -n: OK; shellcheck -e SC1117 mount-dirs.sh init/functions: clean before and after
```

(`./run-tests` itself was not run: it first builds `qubes-rpc` against qubes-utils libraries not installed on
the AWS host. `sh -n` does not apply: the script is bash and dash already rejects the existing `<<<`.)

**Measurements.**
* Real HW (journal of `disp4869`, n=1): `Reload requested from client PID 437 ('systemctl') (unit
  qubes-mount-dirs.service)` 21:53:25.852 → `Reloading finished in 111 ms`, about a third of the service's
  run time; `qubes-mount-dirs.service` is on the critical chain of `qubes-qrexec-agent.service`.
* Lab, same qube and packages, only these files changed (hash-checked): one reload in each of 3 baseline
  boots (381 / 353 / 357 ms, lab), none in 4 patched boots; `running`, 0 failed units everywhere; same
  mounts; identical list of persistent units (253 lines). The full unit count differs (361 vs 356) only by
  alias `.swap` units for symlinks of the already active swap devices, which systemd creates only on a reload
  (`swapon` and `swap.target` active in the patched boot; `evidence/live-lab/units-all-*.txt`).
* Lab, patched + custom-persist: flag files created, `home.mount`/`usr-local.mount` skipped by
  `ConditionPathExists=!…`, no reload, `running`, 0 failed.

**Impact.** About 0.11 s of PID 1 time on the critical path of every qube, disposable and preload boot
(real HW, one boot). **Security.** Qube-internal; custom-persist semantics unchanged. **Risk.** Low; residual:
a user unit linked from `/rw/config` and started from `rc.local` without its own reload. Not tested on
Debian/Whonix templates. **release4.3.** `e1d438f`, 7/7 (4 failed / 3 passed on the unmodified script).

---

## Fix 2 — gui-agent: start the qrexec fork server before autostart

**Commit** `c78cad1` "Start qrexec fork server before processing autostart entries" (round 1: `541b940`).
**Patch** `patches/qubes-gui-agent-linux/0001-Start-qrexec-fork-server-before-processing-autostart.patch`.

**Change.**

```diff
appvm-scripts/usrbin/qubes-session (after "systemctl --user start qubes-graphical-session.target"):
+# Applications started from dom0 wait for the qrexec fork server socket
+# (qubes.WaitForSession), so start the server now instead of in the
+# autostart processing below (its entry has NotShowIn=X-QUBES). It forks
+# into background once the socket is ready; do not capture its output
+# ($(...) or a pipe), the background process keeps stdout/stderr open.
+if [ -x /usr/bin/qrexec-fork-server ]; then
+    /usr/bin/qrexec-fork-server
+fi
appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop:
+NotShowIn=X-QUBES;
```

### Important: this changes what `qubes.WaitForSession` means (Fable's finding)

`qubes.WaitForSession` waits for the fork server socket, then for `systemctl --user is-system-running`.
Until now the socket was created by the autostart program itself, when it reached the fork server entry, so
the service could not return before that program had done its imports and launched the entries before it.
With the fix the socket exists before the autostart program even starts, and the service can return
**before any autostart entry has been launched** (Fable's lab run: at `WaitForSession` exit the baseline
session already ran `qubes-keymap.sh`, `icon-sender` and `gnome-keyring-daemon`; the fixed one ran none of
them, only the fork server and the still-importing autostart program). Consequences:

1. **Preloaded disposables.** dom0 pauses a preload right after `qubes.WaitForRunningSystem` and
   `qubes.WaitForSession` return (`qubes/vm/dispvm.py:684-730`). With the fix it is paused before its autostart
   work has run; that work (about 0.5 s of Python start-up on the one real machine measured, 1.6-2.4 s in the
   lab) then runs after unpause, at the same time as the user's first application — the moment preloading is
   meant to make fast. The magnitude is **not measured**.
2. In every qube the first application can start before `qubes-keymap.sh`, the polkit agent and the other
   autostart programs have been launched (the window grows from "a few entries" to the whole Python start-up).
3. The `qubes.WaitForSession right after qvm-start` column in the lab table below **cannot support a
   speed-up**: the baseline is n=1, the patched boots also contained fix 1, and Fable's two boots of one qube
   gave 8.3 s (baseline) and 38.0 s (with fix 2) for that same measurement — lab noise, in the opposite
   direction.

**Therefore:** the mechanism is safe, but the benefit is unproven. "Up to about 0.5 s on the first
application" is an upper bound for a non-preloaded start on the one machine measured, not a net gain; for
preloaded disposables the change may move work into the visible phase. **It must be measured on real hardware
with preloaded disposables (time from the request to the first window, with and without the change) before
it is proposed upstream.** The commit message states this too.

### Why the foreground start (and not `&`, and not the `trap` variant)

* `qubes-core-qrexec agent/qrexec-fork-server.c:129-139` calls `get_server_socket()` (`unlink`, `socket`,
  `bind`, `listen`, all `exit(1)` on error, `libqrexec/unix-server.c:32-61`) and only then forks; the parent
  `exit(0)`s. Same `main()` on release4.3 (v4.3.15) and main; the fork into background exists since
  `29f5709c` (2015-02-22), in every release (both reviewers). Real hardware, real binary, private socket: plain
  call returns rc 0 in 3.5 ms with the socket present (Fable: 2.4 ms); stale socket replaced; missing or
  unwritable directory, closed stdin, wrong arguments: error exit within 2-6 ms, nothing left running.
  A missing binary is skipped by the `[ -x ]` test.
* **Never capture its output.** The daemon keeps the caller's stdout/stderr. Real hardware (round 2,
  `evidence/round2/fix2-capture-caveat-realhw.txt`): plain call rc 0 after 9 ms; `x=$(qrexec-fork-server …)`
  and `qrexec-fork-server … | cat` were still waiting when a 3 s limit stopped them (rc 124). Fable hit the
  same with `2>&1 | cut`. The code comment now says so.
* `&` (prototype 0004): daemon `SigIgn 0x11006` (SIGINT+SIGQUIT ignored, inherited by everything it starts).
  `( trap - INT QUIT; exec … ) &`: `0x11000`, but the socket is not guaranteed before autostart starts.
  Foreground: `0x11000` and guaranteed ordering. The cost is the coupling to the self-daemonization (stated in
  the comment and commit message).

### Desktop name (corrected)

`qubes-gui-runuser.c:416-419` sets `XDG_CURRENT_DESKTOP=X-QUBES` and `XDG_SESSION_DESKTOP=X-QUBES`, but in the
default Xfce-flavoured templates `appvm-scripts/etc/X11/Xsession.d/60xfce-desktop:14-15` (also used via
`xinitrc.d`) overrides `XDG_CURRENT_DESKTOP` to `XFCE` unless the `guivm` service is set (real hardware:
`XDG_CURRENT_DESKTOP=XFCE`, `XDG_SESSION_DESKTOP=X-QUBES`). This does not matter for the fix:
`qubes-session-autostart` decides from its arguments (`QUBES X-QUBES X-$VMTYPE X-$UPDTYPE`), so the entry is
skipped in every AppVM session. Every Qubes autostart file uses `X-QUBES`; `desktop-file-validate` accepts
`NotShowIn=X-QUBES;` and rejects the prototype's `QUBES`. GuiVMs: `qubes-session` hands over to `$XSESSION`
before the new line; xfce4-session (master and Fedora 44's 4.20.3) and the Qubes i3 autostart helper compare
with literal names (`XFCE`, `I3`), so they still start the entry; `sys-gui-gpu`/`sys-gui-vnc` use LightDM,
which sets its own desktop name. Only a custom GuiVM session that evaluates an inherited
`XDG_CURRENT_DESKTOP=X-QUBES` (Xephyr-mode `sys-gui`, non-Xfce templates) would skip it; such a session
already starts the `OnlyShowIn=X-QUBES` AppVM helpers today.

### Tests and measurements

**Harness** `tests/qubes-session-harness/` (out of tree; gui-agent has no test layout): runs the real
`qubes-session` with stubs; the stub fork server behaves like the real one (bind, fork, parent exits; 0.2 s bind
delay for deterministic ordering) and records inherited SigIgn and that of a service started like
`do_exec()`; the autostart stub applies the real `entry_should_be_started()` of core-agent to the real
`.desktop` file.

```
=== upstream          2 failed, 6 passed  (fork server not started by qubes-session; socket not ready
                                           before autostart: 8 not less than 3)
=== prototype-0004    3 failed, 5 passed  (ordering; sigign=0000000001001006 "6 != 0";
                                           desktop-file-validate rejects "QUBES")
=== trap-variant      1 failed, 7 passed  (ordering not guaranteed)
=== fixed             8 passed            (round 2 commit c78cad1, and the release4.3 commit 64cd05e)
```

**Live lab** (round 1, files hash-checked against the release4.3 commit content; the round-2 change is a
comment only):

| boot | variant | reload lines | `qubes-graphical-session.target` → socket (guest clock) | fork server SigIgn | command via fork server: SigIgn | `WaitForSession` after `qvm-start` (**noise, see above**) |
|---|---|---|---|---|---|---|
| 1 | baseline | 1 | +1.393 s | `0x1011000` | `0x1000000` | — |
| 2 | baseline | 1 | +1.90 s | — | — | — |
| 3 | baseline (reverted) | 1 | +1.353 s | `0x1011000` | `0x1000000` | 8.16 s |
| 4 | fixes 1+2 | 0 | +0.023 s | `0x11000` | `0x0` | 6.42 s |
| 5 | fixes 1+2 | 0 | +0.022 s | `0x11000` | `0x0` | 6.30 s |
| 6 | fixes 1+2, custom-persist | 0 | — | — | — | 6.35 s |
| 7 | fixes 1+2 | 0 | +0.032 s | `0x11000` | `0x0` | 5.61 s |

One fork server per boot; the checked commands ran under `qrexec-fork-ser` (in baseline boot 2 my first
`qvm-run` came before the fork server existed and ran in qrexec-agent's own session: plain `qvm-run` does
not wait for the session). The meaningful result is the ordering (socket ≈1.4-1.9 s → ≈0.02-0.03 s after the
target, n=3 each) and the signal masks.

**Signals (scope corrected).** Commands run directly by the fork server (`qvm-run`, `qubes.VMShell`) now start
with nothing ignored (`0x0`); before, they inherited Python's SIGXFSZ-ignore from the autostart program
(`0x1000000`). Applications started from the menu go through `qubes.StartApp` → `qubes-desktop-run` (Python
and Gio) and still inherit SIGPIPE and SIGXFSZ ignored from that launcher, unchanged by this fix (real
hardware: `xfce4-terminal` under `qubes.StartApp` has `SigIgn 0x1001000`). SIGINT/SIGQUIT stay at their
defaults everywhere (the prototype's blocker is fixed).

**Security argument.** Qube-internal ordering; dom0, qrexec policy and protocol unchanged; same user, session
id, process group, logind scope, SELinux context and standard file descriptors as before (Fable, real hardware);
the only variable lost is `GIO_LAUNCHED_DESKTOP_FILE_PID`.

**Regression risks / behaviour changes.** (1) The `WaitForSession`/preload change above. (2) A user override
that disables the entry (`~/.config/autostart/…` with `Hidden=true`, or a drop-in in
`/etc/qubes/autostart/qubes-qrexec-fork-server.desktop.d/`) no longer prevents the start. (3) A user copy of the
entry without `NotShowIn`, or a locally modified Debian conffile, starts a second instance, which re-binds the
socket and leaves the first running but unreachable (real hardware, case C). (4) Wrapping the new line in
`$(...)` or a pipe would hang the session (comment). (5) SIGXFSZ no longer ignored in commands run directly by
the fork server (no effect unless a file-size limit is set). Not tested: Debian/Whonix templates, GuiVMs,
preloaded disposables.

**release4.3.** Identical files on release4.3 (4.3.21); `64cd05e` cherry-picks cleanly; harness 8/8.

---

## Fix 3 — desktop-linux-common: skip app-menu work for auto-cleanup disposables

Two commits, so maintainers can take the stateless part alone.

### 3A `b3fa052` "Do not update app menus of disposables removed on shutdown"

`patches/qubes-desktop-linux-common/0001-Do-not-update-app-menus-of-disposables-removed-on-sh.patch`

Helper `is_auto_cleanup_dispvm(vm)` (`vm.klass == 'DispVM' and auto_cleanup`, the test of
`qubesappmenus/__init__.py:307` and `:543`). Every handler that only schedules or awaits an update returns early
for such a qube: `domain-create-on-disk` (the awaited one), `domain-feature-set:menu-items` (fired when a new
disposable copies its template's features), `domain-feature-delete:internal` (`use_preload()`),
`property-set:label` (a later label change) and `property-set:provides_network`; the `property-set:guivm`
handler skips its update part but still removes menus from the previous GUI qube. On main the appmenus-dispvm
handlers already require `template_for_dispvms`, which a DispVM never has.

**Dead code, stated:** the early return in the `property-set:provides_network` handler is dead. Two methods
are named `provides_network_setter` (`qubesappmenusext/__init__.py:167` and `:185` upstream); core-admin
registers extension handlers from `cls.__dict__`, so only the second (`property-set:guivm`) is registered
(both reviewers checked the real registry: `property-set:provides_network -> []`). The return is harmless and
becomes effective if that upstream bug is fixed. Not fixed in this series: renaming the method would turn on
a handler that has never run (menu updates on every `provides_network` change), which needs its own review.

Why it is behaviour-preserving: for these qubes `qvm-appmenus --update --force` creates no menu entry and
no icon; it only creates an empty `~/.local/share/qubes-appmenus/<name>`, may copy `default-menu-items` into the
disposable's `menu-items` feature, and runs `xdg-desktop-menu forceupdate` with nothing changed. Nothing reads
the per-disposable directory or that feature (the menu uses the disposable template's `.desktop` files for
running auto-cleanup disposables, `qubes_menu/vm_manager.py:44-48`).

### 3B `0e3479e` "Do not remove app menus of disposables that never had any"

`patches/qubes-desktop-linux-common/0002-Do-not-remove-app-menus-of-disposables-that-never-ha.patch`

A set of names of disposables that were already auto-cleanup when created (`domain-init`, delivered only for
new qubes, after the constructor arguments are set and before the template's features are copied); a name is
forgotten on `property-set:auto_cleanup`/`property-reset:auto_cleanup`, on removal, and when a new
non-auto-cleanup qube reuses it. Removals are skipped only if `has_no_appmenus(vm)`:
`is_auto_cleanup_dispvm(vm) and vm.name in set` (round 2: the first part is new). Skip points:
`domain-remove-from-disk`, `domain-feature-set:internal` (`mark_preload()`, and copies from internal templates
such as `default-mgmt-dvm`), and the removal part of the guivm change. Named disposables later switched to
auto-cleanup (as `qubesadmin/backup/dispvm.py:create_dispvm()` does), toggled ones, and qubes that existed
before qubesd started keep their menus removed.

**Name-reuse race (Fable, closed in round 2).** `admin.vm.Remove` and `DispVM._delete_domain()` drop the qube
from the collection before awaiting `domain-remove-from-disk`; if a new auto-cleanup disposable got the same
name in that window, the round-1 code would have skipped the old qube's removal. The old qube is not an
auto-cleanup disposable, so the added check keeps its removal.

**Corrected counts** (round 2; the second update comes from the copied `menu-items` feature, not from the label:
`clone_properties()` uses `_property_init()` and fires only `clone-properties`, `qubes/__init__.py:764-789`).
Driving the handlers in core-admin's order (`evidence/round2/fix3-lifecycle-counts.txt`; Fable's run through
real core-admin `DispVM` objects gives the same counts):

| lifecycle | upstream | 3A | 3A+3B |
|---|---|---|---|
| disposable, template with `menu-items` | 3 (update, update, remove) | 1 (remove) | 0 |
| disposable, template without `menu-items` | 2 | 1 | 0 |
| preload, template with `menu-items` | 5 | 2 (remove, remove) | 0 |
| preload, template without `menu-items` | 4 | 2 | 0 |
| named disposable | 3 | 3 | 3 |

### Tests (upstream layout, `qubesappmenus/tests.py`)

```
3A PRE (new tests, upstream extension):  3 failed, 3 passed
  auto_cleanup_dispvm_create       AssertionError: 1 != 0   (update awaited)
  auto_cleanup_dispvm_guivm        AssertionError: 1 != 0
  auto_cleanup_dispvm_not_updated  Expected 'mock' to not have been called. Called 1 times.
  named_dispvm_updated PASSED      (named DispVM and AppVM unchanged)
3A POST: 6 passed
3B PRE (3B tests on 3A): 3 failed, 6 passed — all three with AttributeError: no 'on_domain_init'
3B POST: 9 passed
round-2 hardening PRE (new test on round-1 3B code): named_dispvm_removed_name_reused  AssertionError: 0 != 2
round-2 hardening POST: 9 passed
module: Ran 29 tests ... OK (also with -X dev -W error::RuntimeWarning); before the series: 22
pylint qubesappmenus: 10.00/10; pylint qubesappmenusext: no new message
```

Note on the 3B pre-fail (Fable): the three 3B tests fail on 3A only because `on_domain_init` does not exist
yet. Behaviourally, `auto_cleanup_dispvm_not_removed` is the one that tests the change (3A still removes: see
the count table); `dispvm_removed_if_it_may_have_menus` and `named_dispvm_removed_name_reused` are regression
guards (the second one does fail behaviourally on the round-1 3B code, above).

**Security argument.** dom0 change in a cosmetic extension: it removes calls whose output is nothing for these
qubes; no new parsing of qube data, no privilege or policy change. The only security-relevant risk, a stale
menu entry with an old label colour after a qube is removed, is avoided: removal is skipped only for qubes that
are auto-cleanup disposables now and were so from creation in this qubesd run.

**Regression risks.** An auto-cleanup disposable no longer gets the empty per-qube directory or the copied
`menu-items` feature (no reader found). A per-qube directory created for such a disposable by something else
(a manual `qvm-appmenus --update/--init/--set-whitelist disp1234`) is no longer removed at disposal; no menu
entry is involved. Menus left behind by a failed removal of an older qube of the same name are no longer cleaned
by an unrelated disposable's removal.

**release4.3** (`5f5d2ab`, `da8eefa`, exported without tests). Besides the same changes, the 3A backport adds
the auto-cleanup guard to `on_feature_del_appmenus_dispvm` and to the first `on_feature_set_appmenus_dispvm`:
release4.3 lacks main's `template_for_dispvms` guard there (Gemini); the delete handler is active (disposables
copy `appmenus-dispvm` from their template), the set handler is shadowed by the menu-items handler of the same
name and would become active if main's rename were backported. Out-of-tree test
`tests/dlc-r43/test_r43_extension.py` (release4.3 has no extension test scaffolding):

```
round-1 backport (ab9b036): 2 failed, 3 passed
  test_000_auto_cleanup_dispvm_not_updated   Tuples differ: (1, 0) != (0, 0)   (appmenus-dispvm delete)
  test_003_named_dispvm_removed_name_reused  Tuples differ: (1, 0) != (1, 2)
round-2 backport (da8eefa): 5 passed; release4.3's own suite: Ran 14 tests ... OK
upstream release4.3 (3667bff), for reference: 4 failed, 1 passed
```

---

## Fix 4 — Linux: use the Xen TSC frequency for `cpu_khz` (PV, PVH, HVM)

**Commits** qubes-linux-kernel `a955075` "Skip PIT based CPU frequency calibration in Xen guests" (adds
`0001-x86-xen-Use-the-Xen-provided-TSC-frequency-for-cpu_k.patch` as `Patch41:` in `kernel.spec.in`);
qubes-vmm-xen-stubdom-linux `c9790af` (6.18.62 version in `linux/patches/` + `series`, applied by quilt).

**Kernel change** (`arch/x86/xen/time.c`, round 2):

```diff
-static void __init xen_init_time_common(void)
+static void __init xen_init_time_common(bool early)
 ...
 	x86_platform.calibrate_tsc = xen_tsc_khz;
+	/*
+	 * Native CPU frequency calibration falls back to the PIT, which PVH
+	 * and PV domU guests do not have: each of its ~100000 port reads traps
+	 * into Xen before it gives up. Replace it only before the early TSC
+	 * calibration, the late one in tsc_init() expects the native hook.
+	 */
+	if (early)
+		x86_platform.calibrate_cpu = xen_tsc_khz;
 	x86_platform.get_wallclock = xen_get_wallclock;
 ...
 void __init xen_init_time_ops(void)
-	xen_init_time_common();
+	xen_init_time_common(true);
 ...
 void __init xen_hvm_init_time_ops(void)
 	static bool hvm_time_initialized;
+	static bool hvm_time_delayed;
 ...
 		pr_info("Delay xen_init_time_common() as kernel is running on vcpu=%d\n", ...);
+		hvm_time_delayed = true;
 		return;
 ...
-	xen_init_time_common();
+	xen_init_time_common(!hvm_time_delayed);
```

PV dom0 and the PV stubdomain reach it from `xen_pv_init_platform()`, PVH/HVM from `xen_hvm_guest_init()`, both in
`init_hypervisor_platform()` right before `tsc_early_init()` (`setup.c:1019-1021`), with the shared info page
mapped. Same function for both hooks as KVM (`kvmclock.c:346-347`).

**kexec WARN_ON (corrected and now avoided).** If an HVM/PVH guest boots on a vCPU ≥ 32 (MAX_VIRT_CPUS; only
after kexec/kdump), `xen_hvm_init_time_ops()` is delayed to `xen_hvm_smp_prepare_boot_cpu()` (`smp_hvm.c:24`),
after `tsc_early_init()` ran with the native hooks. If that early calibration did not find the frequency — always
for PVH, and **also for HVM when the quick PIT calibration fails** (the round-1 report wrongly said HVM never gets
there; the lab shows it failing in HVM) — `tsc_init()` calibrates again with
`determine_cpu_tsc_frequencies(false)`, which has `WARN_ON(x86_platform.calibrate_cpu != native_calibrate_cpu)`
(`tsc.c:1455`); the round-1 patch would have triggered it once (a panic with `panic_on_warn`). Round 2 does not
install the hook on the delayed call, so that path behaves exactly as today. Still kexec-only, not a
configuration Qubes uses.

**What was run.** Single files `arch/x86/xen/time.c` from git.kernel.org stable: v7.3.7
(`qubes-linux-kernel/version`), v6.18.62 (stubdom main), v6.6.44 (stubdom release4.3); blob hashes equal the
stable tags (`5c782225…`, `96521b18…`, `52fa5609…`; stable-6.18 6.18.66 and stable-6.12 6.12.120 have the
6.18.62 blob). `patch --dry-run -p1` (`evidence/round2/fix4-kernel-dryrun.txt`): 7.3.7 patch exact on v7.3.7;
6.18.62 patch exact on v6.18.62 and v6.6.44; cross-version with a 2-3 line offset. Model
(`scripts/kernel-mockcheck.sh`, `evidence/round2/fix4-kernel-model.txt`): the three changed functions,
extracted from each patched file and compiled against stub declarations with
`-Wall -Wextra -Werror -fsanitize=address,undefined`, end with `calibrate_cpu` = PV `xen_tsc_khz`, HVM/PVH
`xen_tsc_khz`, HVM/PVH delayed `native_calibrate_cpu_early` (upstream: native in all three; round 1: Xen in all
three). **Not compiled as part of a kernel, not booted.**

**Effect per guest type.** PVH qubes: the ~100 000 port reads disappear, `cpu_khz` unchanged (it already falls
back to `tsc_khz`). PV stubdomain (every HVM qube start): same loop removed; real-HW duration unknown (no timestamps
in its console log). HVM qubes: little gain (Xen emulates the PIT; the lab shows ~1.5 ms); `cpu_khz` becomes
exactly `tsc_khz`. PV dom0: `cpu_khz` becomes the Xen TSC frequency instead of CPUID leaf 0x16 or a real-PIT
measurement (cosmetic); saves the dom0 PIT calibration. No other Xen code calibrates; `TSC_KNOWN_FREQ` already
skips the delayed refinement; `loops_per_jiffy` comes from `tsc_khz`.

**Cost removed (real hardware, not re-measured after the change).** `disp4869` (PVH, 7.3.4):
`[0.000004] HVMOP_pagetable_dying not supported` → `[0.067232] tsc: Fast TSC calibration failed`: **67.2 ms per
PVH qube boot**, ≈0.67 µs per port access for ~100 000 accesses, same order as Fable's 0.83-0.92 µs per
port-0x42 read from user space (`/dev/port`, syscall baseline subtracted).

**Security.** Guest kernel only; no Xen or dom0 change; the value is the pvclock data the guest already trusts for
`tsc_khz`. Upstream submission would need the human author's Signed-off-by (not added, per the brief) and would
have to follow Christopherson's "x86: Try to wrangle PV clocks vs. TSC" series if it lands.

**release4.3 / other branches.** Stubdom release4.3 (Linux 6.6.44): `84e004d`, patch exact. qubes-linux-kernel has
no release4.3 branch; the 6.18.62 patch applies unchanged to stable-6.18 and stable-6.12.

---

## Lab and local hygiene

* Round 1: one throwaway qube `pb-startup-1` (StandaloneVM clone of `fedora-44-xfce`), 7 boots 02:54-03:07 UTC,
  removed; no LV left; vm-pool 29.22 % before and after; no other qube, dom0 file, service or package touched;
  nothing installed in the qube. My first reboot script used an unsupported `qvm-check --halted` and called
  `qvm-kill` on the already halted qube (the guest journal shows a clean poweroff).
* Round 2: no lab use. Real hardware: one small fork-server test on a private socket in
  `/home/user/qubes-perf1/broad-review/tmp-vm-startup/` (daemons killed, directory removed) and read-only `/proc`.
* AWS: everything under `impl/vm-startup/` and `patches/<repo>/`; nothing written to `/srv/qubes-lab/patches/`.
  See the incident in the changelog: one vm-idle export was deleted by mistake and restored.
