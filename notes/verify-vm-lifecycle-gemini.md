# Adversarial Verification Report — `vm-lifecycle` (`gemini`)

Reviewer: `gemini/gemini-4-carbon` (hostile adversarial verifier)
Target report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/vm-lifecycle.md`
Artifacts audited: `/srv/qubes-lab/runs/perf-broad-20261208/vm-lifecycle/` (`patches/0001..0005`, `patches/work/test_lvm_cache.py`, `analyze.py`, `raw/*`), upstream clones in `/srv/qubes-lab/runs/perf-broad-20261208/src/*` (`notes/upstream-commits.txt`) and `/srv/qubes-lab/repos/*`, exact upstream Linux `v7.3.7` files fetched from `git.kernel.org`, live AWS dom0 read-only logs, and real-hardware read-only `/proc` + journal + `dmesg` on `disp4869` (Qubes 4.3, Fedora 44, kernel `7.3.4-1.qubes.fc41.x86_64`, Intel Core Ultra 7 270K Plus).

---

## Summary Verdict Table

| Finding | Patch | Verdict | Key Adversarial Corrections / Issues Found |
|---|---|---|---|
| **F1** — `qrexec-fork-server` started last via Python XDG autostart (~0.50 s on 1st GUI app, real HW) | `0004` | **CONFIRMED-WITH-CORRECTIONS** (finding real; **Patch 0004 has a signal regression**) | Real-HW 0.50 s cost verified on `disp4869` (`21:53:30.155` -> `21:53:30.654`). **CRITICAL BUG in Patch 0004:** `/usr/bin/qrexec-fork-server &` in non-interactive `bash` (`qubes-session`) sets `SIGINT=SIG_IGN` and `SIGQUIT=SIG_IGN` (`SigIgn: 0x6`, POSIX §2.11). `qrexec-fork-server.c:44-45,140-141` never resets `SIGINT`/`SIGQUIT`, so **every `user` qrexec service and non-interactive `qvm-run` command inherits ignored `SIGINT`/`SIGQUIT`**. Also, the report's claim that `wait` blocks on `qrexec-fork-server` is **false** (`qrexec-fork-server.c:131-139` self-daemonizes via `fork()` + `exit(0)`). Fix: invoke `/usr/bin/qrexec-fork-server` **synchronously without `&`** (with `[ -x ... ]`). |
| **F2** — Every disposable awaits dom0 `qvm-appmenus` before starting (2–5 runs per lifecycle) | `0005` | **CONFIRMED-WITH-CORRECTIONS** (finding real; **root cause & regression risk misdiagnosed; Patch 0005 buggy/incomplete**) | `qubesappmenus/__init__.py:307-308,543-544` **already immediately `return`s for `vm.klass == 'DispVM' and vm.auto_cleanup`** — unnamed disposables **never** get `.desktop` files or icons from `qvm-appmenus` (`qubes-desktop-linux-menu` reuses `vm.template`'s `.desktop` files, `desktop_file_manager.py:112-132`). Thus the report's regression note (*"menu entries of a new disposable can appear up to ~1 s later"*) is **false**, and `qvm-appmenus` only runs a wasteful `appmenus_init` + `xdg-desktop-menu forceupdate`. **Patch 0005 bugs:** (1) `if not self.vm_tasks.get(vm.name):` confuses a pending `remove_appmenus` task (`mark_preload` `internal=True`) with an update, and spawns a *duplicate* `update_appmenus` if `label_setter` already finished during `storage.create()`; (2) omits `if vm.app.vmm.offline_mode: return`; (3) omits `vm.klass == 'DispVM'`; (4) still burns 2–5 background dom0 `runuser`+`sh -l`+`qvm-appmenus` runs during boot instead of skipping `auto_cleanup` `DispVM`s in `qubesappmenusext` altogether. |
| **F3** — Obsolete `systemctl daemon-reload` in `mount-dirs.sh` (111 ms real HW, critical path) | `0001` | **CONFIRMED** | Verified on `disp4869` (`Reloading finished in 111 ms`, `qubes-mount-dirs.service` `+316ms` on critical chain of `qubes-qrexec-agent.service`) and lab exec trace (all 18 system generators re-run at `310.73s`). Exhaustively verified across `custom-persist`, `bind-dirs`, `qubes-sysinit.sh`, `setup-minimal-vm` (runs its own `daemon-reload`), `update-proxy-configs` (runs later in `qubes-misc-post`), Debian/Fedora/Arch packaging, and Whonix repos: **nothing depends on this `daemon-reload`**. |
| **F4** — PVH kernels do ~100,000 PIT I/O port VM exits in `quick_pit_calibrate()` (67 ms real HW) | `0002` | **CONFIRMED-WITH-CORRECTIONS** (finding real; **missed Linux PV stubdomain & cited v6.18 vs v7.3.7**) | Fetched exact upstream `v7.3.7` (`qubes-linux-kernel/version` = `7.3.7`; report cited `v6.18`, patch applies to `v7.3.7` at line 634 offset +2). Verified exact port count (**100,005 `inb` + 4 `outb` = 100,009 VM exits**), real-HW `disp4869` `dmesg` (`[0.000004]` -> `[0.067232]` = **67.23 ms**; Xen caps guest CPUID leaf at `0xd`, masking Intel leaf `0x16`), and KVM/VMware/Hyper-V/ACRN/Jailhouse precedents. **Missed scope:** Patch 0002 puts `calibrate_cpu = xen_tsc_khz` in `xen_hvm_init_time_ops()`, which **misses Xen PV domUs — specifically Qubes's Linux PV stubdomain (`qubes-vmm-xen-stubdom-linux`, `CONFIG_XEN_PV=y`, Linux `6.18.62`)**, which boots on every HVM qube start (`sys-net`, `sys-usb`, etc.) and was verified in `/var/log/xen/console/guest-sys-net-dm.log-20261206.gz` to hit the exact same `"Hypervisor detected: Xen PV"` -> `"tsc: Fast TSC calibration failed"` 100,009-`#GP` loop. Moving the assignment into `xen_init_time_common()` (and patching `stubdom-linux` too) fixes PVH, HVM, and PV stubdomains. |
| **F5** — `qubesd` event loop frozen during synchronous `libvirt` `createWithFlags` (1.0–1.42 s lab; 21.5 s on vif timeout) | — | **CONFIRMED-WITH-CORRECTIONS** (finding real; **proposed `asyncio.to_thread` fix is insufficient**) | Lab `qping` evidence verified (`1.196s` in `start1`, `21.5s` in `disp1`), lab-only duration honestly labeled. **Correction on proposed fix:** merely wrapping `self.libvirt_domain.createWithFlags()` in `asyncio.to_thread()` will **still block `qubesd`'s main loop** whenever any client queries VM state (`get_power_state()` / `is_running()`) during startup, because `virtxend` holds `virDomainObjLock(vm)` across `libxlDomainStart` (the exact per-domain lock noted in `bc93a9b`, `qubesvm.py:1665-1667`), plus sharing one `virConnectPtr` across threads requires ensuring `Transient` state readers avoid synchronous libvirt RPCs while build is in flight. |
| **F6** — (R4.3 only) `qvm-shutdown` of a slow guest freezes `qubesd` (43.6 s observed in lab) | — | **CONFIRMED** | Verified installed `qubes-core-dom0-4.3.53` lacks `bc93a9b3a430` (`origin/release4.3` HEAD is `16d5a733 version 4.3.53`; `bc93a9b` is on `main` / 4.4 only) and `raw/cycle1/shut1` `qping` confirms a `43.628s` `qubesd` freeze. |
| **F7** — LVM pool: full `lvs` per volume step (3/start, 5/stop) + udev `udev-block-add-change` process storm (~160 procs) | `0003` | **CONFIRMED-WITH-CORRECTIONS** (counts & start coalescing confirmed; **shutdown savings overstated & sync `reset_cache()` race**) | Counts in `boot0` (`3 lvcreate, 3 lvs, 156 udev procs`), `shut0` (`2 lvrename, 2 lvremove, 2 blkdiscard, 5 lvs, 167 udev procs`), and `disp1` (`361 udev procs`) verified from `raw/*.procs`. `pytest` re-run confirmed (`4 failed -> 7 passed`). **Two corrections on Patch 0003:** (1) On shutdown, 3 of the 5 `lvs` calls are **sequential** inside `private.stop()` (`_commit()` `lvm.py:512`, `lvm.py:516`, and `stop()` `finally:` `lvm.py:835` which runs a redundant `lvs` right after `:516` with **zero** LVM change in between!) — Patch 0003 does **not** eliminate `:835`; (2) synchronous `reset_cache()` / `refresh_cache()` (`lvm.py:997-1010`, called by `.usage`) bypasses `_reset_cache_started`/`_reset_cache_done`, so an older in-flight `init_cache_coro()` could overwrite a newer sync `reset_cache()` result if `size_cache_time` > 30 s. |
| **F8** — `Persistent=true` timers catch up at every boot of template-based qubes and delay `qubes.WaitForRunningSystem` (preloads) | — | **CONFIRMED-WITH-CORRECTIONS** (finding real for `unbound-anchor`/`raid-check`; **primary proposed fix breaks `fstrim`/`logrotate` in long-running AppVMs**) | `unbound-anchor.timer` and `raid-check.timer` lack `RandomizedDelaySec=`, so stale template stamps fire them at `t=0` and block `systemctl --wait is-system-running` (`12s` DNS timeout only in *offline/airgapped* qubes; `63ms` in networked `disp4869`). **Regression in proposed fix:** adding `ConditionPathExists=/run/qubes/persistent-full` to `fstrim.service` and `logrotate.service` **disables thin-pool TRIM on `/rw` and log rotation in long-running AppVMs/NetVMs** (on real-HW `disp4869`, `fstrim.service` trimmed **8.4 GiB on `/rw` `/dev/xvdb`** and **11.9 GiB on `/`**!). Moreover `fstrim.timer` (`RandomizedDelaySec=100min`) and `logrotate.timer` (`RandomizedDelaySec=1h`) already delay catch-up past boot. Fix should disable `raid-check.timer` in `75-qubes-vm.preset` and set `Persistent=false` (or `RandomizedDelaySec=`) on timers, **not** `ConditionPathExists=/run/qubes/persistent-full` on `fstrim`/`logrotate`. |
| **F9** — Small items (`WaitForSession` 0.1 s poll; `start_daemon` `runuser`; `SetMonitorLayout` `xrandr` poll) | — | **CONFIRMED** | All three citations (`qubes.WaitForSession:10-12`, `qubesvm.py:2411-2435`, `qubes-set-monitor-layout:13`) and cautious maintainer-tradeoff framing verified. |

---

## Detailed Findings & Focus-Area Proofs

### Focus (1) / F3 & Patch 0001 — Removing `systemctl daemon-reload` from `mount-dirs.sh`

**Verdict: CONFIRMED (Patch 0001 is minimal, safe, and has no hidden dependencies).**

1. **Code & Git History Verification (`qubes-core-agent-linux@573c5c0`):**
   * `vm-systemd/mount-dirs.sh:50` executes `under_systemd && systemctl daemon-reload || exit 0`.
   * Full git log inspection in `/srv/qubes-lab/repos/qubes-core-agent-linux` confirms the exact history:
     * `6e7bed01d4` (2025-01-23) converted `/home` and `/usr/local` from `/etc/fstab` entries into static units `vm-systemd/home.mount` and `vm-systemd/usr-local.mount`.
     * `91d312aef5` (2025-01-26) added `systemctl daemon-reload` because `disable_persistent_home()` and `disable_persistent_usrlocal()` wrote runtime systemd drop-ins `/run/systemd/system/{home,usr-local}.mount.d/30_qubes.conf` (`What=/home`, `What=/usr/local`).
     * `0a8274bd49` (2025-02-27) removed those runtime drop-ins completely and switched `init/functions:290-298` to `touch /var/run/qubes/disable_persistent_{home,usrlocal}_dir`, checked by `ConditionPathExists=!/var/run/qubes/disable_persistent_*_dir` in `home.mount:2` and `usr-local.mount:2`, while forgetting to remove `systemctl daemon-reload` from `mount-dirs.sh:50`.
2. **Proof that nothing else depends on `mount-dirs.sh`'s `daemon-reload`:**
   * **`custom-persist` (`mount-dirs.sh:17-48`, `home.mount`, `usr-local.mount`):** `qubes-mount-dirs.service:9` specifies `Before=local-fs.target rw.mount usr-local.mount home.mount qubes-gui-agent.service`. `systemd` evaluates `ConditionPathExists=!` at the moment `home.mount` and `usr-local.mount` transition to `activating`, which is strictly *after* `mount-dirs.sh` exits. No `daemon-reload` is needed for `ConditionPathExists=`.
   * **`/rw` mount (`mount-dirs.sh:8-12`):** Whether `/rw` is mounted from `/dev/mapper/snapshot-private` (`ephemeral-storage`, commit `ff419e71`) or `/dev/xvdb` (`/etc/fstab` `noauto`), `systemd` tracks active mounts directly via kernel `/proc/self/mountinfo` poll notifications, not `daemon-reload`.
   * **`bind-dirs` (`vm-systemd/qubes-bind-dirs.service`, `vm-systemd/bind-dirs.sh`) & `/usr/local/lib/systemd/system`:** `qubes-bind-dirs.service:3,6` has `After=qubes-mount-dirs.service local-fs.target rw.mount home.mount usr-local.mount` and `Requires=qubes-mount-dirs.service home.mount usr-local.mount`. When `mount-dirs.sh:50` runs today, **neither `usr-local.mount` nor `qubes-bind-dirs.service` has run yet**! Thus `mount-dirs.sh`'s `daemon-reload` *never* saw units placed in `/usr/local/lib/systemd/system` or bind-mounted via `bind-dirs.sh` anyway (and `bind-dirs.sh:175` uses `mount --bind`, creating no unit files).
   * **Runtime drop-ins / generators earlier in boot (audited across `qubes-core-agent-linux`, `qubes-gui-agent-linux`, `qubes-linux-utils`, `qubes-core-qrexec`, and all Whonix/Kicksecure repos in `/srv/qubes-lab/repos/`):**
     * `qubes-sysinit.service` (`vm-systemd/qubes-sysinit.sh:1-87`, runs `Before=sysinit.target` and `Before` `qubes-mount-dirs.service`): writes only `/run/qubes/*`, `/run/qubes-service/*`, and `/run/qubes-service-environment` — zero systemd unit files, drop-ins, or `/etc/fstab` changes.
     * `qubes-setup-minimal-vm.service` (`vm-systemd/setup-minimal-vm:36-39`, runs `After=qubes-sysinit.service` when `minimal-netvm`/`minimal-usbvm` is enabled): writes `/run/systemd/zram-generator.conf` and **already executes its own `systemctl daemon-reload` on line 39**.
     * `network/update-proxy-configs:122-144,201-211` (writes `/run/systemd/system/packagekit.service.d/30_qubes_proxy.conf` on Arch and `/run/systemd/user/gnome-software.service.d/30_qubes.conf`): invoked by `vm-systemd/misc-post.sh:7` (`qubes-misc-post.service`), which runs `After=network-pre.target qubes-bind-dirs.service` — long *after* `qubes-mount-dirs.service`.
     * Whonix (`qubes-whonix`, `whonix-firewall`, `anon-gw-anonymizer-config`, `anon-ws-disable-stacked-tor`, `helper-scripts`, `security-misc`): `whonix-firewall.service:42` only has `After=qubes-mount-dirs.service`; no early-boot unit writes runtime unit files expecting `mount-dirs.sh` to reload PID 1.
   * **Debian vs Fedora vs Arch vs older templates:** `mount-dirs.sh`, `home.mount`, `usr-local.mount`, and the `/etc/fstab` without `/rw/home` or `/rw/usrlocal` are all shipped together in the same `qubes-core-agent` source package (`4.3.19+`). Even if a user manually modified `/etc/fstab` on an older Debian template and declined dpkg's conffile replacement on upgrade, `systemd-fstab-generator` runs at initial PID 1 startup before `qubes-mount-dirs.service` anyway, so removing `daemon-reload` in `mount-dirs.sh` changes nothing.
3. **Evidence Verification:**
   * Real-HW `disp4869` journal verified verbatim: `21:53:25.852479 Reload requested from client PID 437 ('systemctl') (unit qubes-mount-dirs.service)` -> `21:53:25.964173 Reloading finished in 111 ms`; `systemd-analyze critical-chain qubes-qrexec-agent.service` shows `qubes-mount-dirs.service @3.098s +316ms` directly on the critical chain.
   * Lab `raw/tstart1.execs.txt` verified: all 18 generators in `/usr/lib/systemd/system-generators/*` execute at `301.423s..301.479s` and re-execute at `310.733s..310.798s` immediately after `systemctl` PID 389 (`310.625s`).
   * Patch `0001` is minimal, clean, passes `bash -n`, and preserves all security properties.

---

### Focus (2) / F1 & Patch 0004 — Starting `qrexec-fork-server` directly in `qubes-session` + `NotShowIn=QUBES;`

**Verdict: CONFIRMED-WITH-CORRECTIONS (Finding & 0.50 s real-HW measurement confirmed; Patch 0004 has a signal-disposition regression and an erroneous `wait` analysis).**

1. **Real-Hardware & Lab Evidence Verification:**
   * Verified directly on `disp4869`:
     * `qubes-qrexec-agent.service` started: `21:53:27.732541`
     * `/tmp/.X11-unix/X0` mtime: `21:53:28.362722` (`+0.63 s`)
     * `qubes-gui[689]: Ok, somebody connected.`: `21:53:29.588106` (`+1.86 s`)
     * `qubes-graphical-session.target` reached: `21:53:30.155165` (`+2.42 s`)
     * `/var/run/qubes/qrexec-server.user.sock` ctime/mtime: `21:53:30.654723` (**`+0.500 s` after `qubes-graphical-session.target`**)
     * `qubes.StartApp+xfce4-terminal-dom0`: `21:53:30.838649` (`+3.11 s`)
   * Because `user@1000.service` already reached `default.target` at `21:53:28.264766`, `qubes.WaitForSession` (`qubes-core-qrexec/qubes-rpc-base/qubes.WaitForSession:10-19`) is bottlenecked solely on `/var/run/qubes/qrexec-server.$user.sock`, waiting while `qubes-session-autostart` imports Python/pyxdg/PyGObject/dbus and launches preceding `/etc/xdg/autostart/*.desktop` files.
2. **CRITICAL REGRESSION IN PATCH 0004 (`SIGINT` and `SIGQUIT` ignored in all user qrexec commands!):**
   * Patch 0004 adds `/usr/bin/qrexec-fork-server &` to `/usr/bin/qubes-session` (`#!/bin/bash --`, non-interactive shell, job control disabled).
   * Per POSIX Shell Command Language §2.11, when a non-interactive shell without job control runs an asynchronous command (`cmd &`), it sets **`SIGINT = SIG_IGN` and `SIGQUIT = SIG_IGN`** in the child. Verified live on `disp4869`:
     ```text
     $ bash -c 'grep SigIgn /proc/self/status; /bin/sleep 1 & grep SigIgn /proc/$!/status; wait'
     SigIgn: 0000000000000000
     SigIgn: 0000000000000006   # bit 1 (SIGINT) | bit 2 (SIGQUIT)
     ```
     Whereas today (launched via `Gio.DesktopAppInfo.launch()`), live PID 978 (`qrexec-fork-server`) on `disp4869` has `SigIgn: 0000000001011000` (`SIGINT` and `SIGQUIT` at `SIG_DFL` = `0`).
   * In `qubes-core-qrexec/agent/qrexec-fork-server.c`:
     * `main()` (`:140-141`) only sets `signal(SIGCHLD, SIG_IGN); signal(SIGPIPE, SIG_IGN);`.
     * `do_exec()` (`:44-45`) only resets `signal(SIGCHLD, SIG_DFL); signal(SIGPIPE, SIG_DFL);`, and `libqrexec/exec.c:278` only resets `SIGPIPE`.
   * Because `SIG_IGN` is preserved across `fork()` and `execve()`, and POSIX forbids non-interactive shells (`execl(shell, ..., "-c", cmd, NULL)` at `qrexec-fork-server.c:58`) from resetting signals inherited as `SIG_IGN`, **every user-level Qubes RPC service and every `qvm-run` command routed through `qrexec-fork-server` (`qrexec-agent.c:691-700`) will permanently ignore `SIGINT` (`Ctrl-C`) and `SIGQUIT` (`Ctrl-\`)!**
3. **False `wait` Claim & Trivial Fix:**
   * The report states: *"Note: the later bare `wait` in `qubes-session` then waits on the fork server instead of falling through to `sleep inf` — both keep the script alive, same behaviour."*
   * **Refuted by `qrexec-fork-server.c:129-139`:** `qrexec-fork-server` binds `/var/run/qubes/qrexec-server.$user.sock` synchronously (`get_server_socket(socket_path)`) and then **daemonizes itself (`fork()` + parent `exit(0)`)**!
   * Therefore, `qubes-session` MUST invoke it **synchronously without `&`**:
     ```bash
     if [ -x /usr/bin/qrexec-fork-server ]; then
         /usr/bin/qrexec-fork-server
     fi
     ```
     This keeps `SIGINT`/`SIGQUIT` at `SIG_DFL`, guarantees the socket is bound and listening before `qubes-session-autostart` starts, and returns `0` to `qubes-session` in <1 ms (`wait` still falls through to `sleep inf`).
4. **Environment, Session, PAM/logind, SELinux, Double-Start & Non-GUI Checks:**
   * **Environment / PAM / SELinux / FDs:** Diffing `/proc/834` (`qubes-session`) vs `/proc/978` (`qrexec-fork-server`) on `disp4869` and tracing `qubes-run-xorg` (both Fedora `/etc/X11/xinit/xinitrc` and Debian `/etc/X11/Xsession qubes-session`) confirms `qubes-session` at line 61 already has the final PAM/logind `session-2.scope` cgroup, `loginuid=1000`, SELinux context (`unconfined_u:unconfined_r:unconfined_t:s0-s0:c0.c1023`), `Umask=0022`, FDs (`0->/dev/null`, `1,2->~/.xsession-errors`), `DBUS_SESSION_BUS_ADDRESS`, `DISPLAY=:0`, `SSH_AUTH_SOCK`, `XDG_*`, `QT_*`, `QUBES_ENV_SOURCED=1`, and (via `set -a` at line 46) `VMTYPE` and `UPDTYPE`, and has already pushed them to `systemd --user` and `dbus` at line 56. Only `GIO_LAUNCHED_DESKTOP_FILE_PID` disappears (cleaner).
   * **Packaging & GuiVM / full desktop:** Both `qubes-session` and `qubes-qrexec-fork-server.desktop` live in the same package (`qubes-gui-agent-linux`), preventing version-skew double starts. Full desktop sessions (`guivm-gui-agent` / `xfce4-session` / `lightdm`) use `XDG_CURRENT_DESKTOP=XFCE` (or `GNOME`/`KDE`), never `QUBES`, so `NotShowIn=QUBES;` keeps autostart working there.
   * **User override double-start edge case:** In `qubes-session-autostart:92-101`, a user-created `~/.config/autostart/qubes-qrexec-fork-server.desktop` overrides `/etc/xdg/autostart/` completely (and ignores `Hidden=true` for the direct `qubes-session` call); if present without `NotShowIn=QUBES;`, a second `qrexec-fork-server` would run `unlink(socket_address)` (`unix-server.c:37`) and orphan the first daemon. Uncommon in default installs, worth noting.
   * **Ordering vs other autostart helpers:** Checked `window-icon-updater/icon-sender:280-291`: `initial_sync()` calls `QueryTree(root)` on startup, so window icon tinting is **not** lost if the first app maps a window before `icon-sender` autostarts. However, on a virgin home directory, `gtk4-workarounds.sh` (`~/.config/gtk-4.0/gtk.css`), `xfsettingsd`, `qubes-keymap.sh`, and `qrexec-policy-agent` may still be starting concurrently with the first app.
   * **Non-GUI qubes (`/qubes-gui-enabled=False` or `guivm=""`):** `qubes-gui-agent.service:12` `ExecCondition` skips starting `qubes-gui`/`qubes-session`, and `qubes.WaitForSession:7` skips the fork-server socket loop, only running `systemctl --user --wait is-system-running` (`qrexec-agent` spawns sessions directly via PAM). Completely unaffected.

---

### Focus (3) / F2 & Patch 0005 — Not awaiting appmenu generation for disposables

**Verdict: CONFIRMED-WITH-CORRECTIONS (The ~0.96–0.98 s lab startup stall and 3–5 dom0 `qvm-appmenus` invocations per disposable lifecycle are real; however, the report misidentifies what `qvm-appmenus` does for disposables, states a false regression risk, and Patch 0005 has task-tracking bugs and leaves all the wasted dom0 CPU work running).**

1. **What `qvm-appmenus` Actually Does for Disposables (`qubes-desktop-linux-common@992d022`):**
   * In `qubesappmenus/__init__.py`:
     * `appmenus_create()` (`:307-308`): `if vm.klass == 'DispVM' and vm.auto_cleanup: return`
     * `appicons_create()` (`:543-544`): `if vm.klass == 'DispVM' and vm.auto_cleanup: return`
   * **Unnamed (`auto_cleanup=True`) disposables NEVER have `.desktop` files or colored icons generated by `qvm-appmenus`!**
   * Checked `qubes-desktop-linux-menu@621a7734` (`qubes_menu/vm_manager.py:44-48`, `qubes_menu/desktop_file_manager.py:111-132`): the Qubes 4.3 desktop menu tracks running `auto_cleanup` `DispVM`s via Admin API events and launches apps in them by rewriting the parent DVM template's `.desktop` command (`"freshly-minted DispVMs don't have their own .desktop files"`).
   * Why `UpdateAppMenusFor+dispXXXX` still burned 0.87–0.89 s in `raw/disp1.procs`:
     1. `qubesappmenusext/__init__.py:74` runs `guivm.run_service_for_stdio("qubes.UpdateAppMenusFor+" + vm.name)` -> in dom0: `runuser -u user -- /usr/lib/qubes/qubes-rpc-multiplexer ...` (`#!/bin/sh -l`, sourcing `/etc/profile.d/*`, spawning `hostnamectl`, `grepconf.sh`, `find /etc/debuginfod`, etc. — verified in `raw/disp1.procs`) -> `qubes.UpdateAppMenusFor` -> `qvm-appmenus --update --force --quiet -- dispXXXX`.
     2. `appmenus_update()` (`:718-736`) calls `appmenus_init()` (`:595-641`, creating an empty `~/.local/share/qubes-appmenus/dispXXXX` directory), skips `appicons_create` and `appmenus_create`, and then **unconditionally runs `subprocess.call(['xdg-desktop-menu', 'forceupdate'])` (`:736`)** for zero changed files!
   * **Correction to Report's Regression Risk & Security Check:**
     * The report claims: *"Regression risk. Low: menu entries of a new disposable can appear up to ~1 s later"*. **False** — `qvm-appmenus` creates zero menu entries for `auto_cleanup` disposables today.
     * **Security:** Because no `.desktop` launchers, icons, labels, or policy entries are produced by `qvm-appmenus` for `auto_cleanup` disposables, not awaiting (or skipping) `update_appmenus` **cannot** cause missing/stale security-relevant menu state, wrong-label icon confusion, or policy bypass. Named `DispVM`s (`auto_cleanup=False`) still take the synchronous `await self.update_appmenus(vm)` path.
2. **Bugs & Races in Patch 0005 (`0005-desktop-linux-common-do-not-await-appmenus-for-disposables.patch`):**
   * **Bug A — `if not self.vm_tasks.get(vm.name):` conflates `remove_appmenus` with `update_appmenus` and fails to coalesce when `storage.create()` is slower than `update_appmenus`:**
     * For a preloaded disposable (`DispVM.gen_disposable(..., preload=True)`, `dispvm.py:1003-1008`): `add_new_vm` triggers `property-set:label` (queuing `update_appmenus`), and `mark_preload()` (`:1026`) sets `self.features["internal"] = True` (queuing `remove_appmenus`, `qubesappmenusext/__init__.py:240-241`), both *before* `await dispvm.create_on_disk()`. During `await self.storage.create()`, both tasks start running. If `update_appmenus` finishes first while `remove_appmenus` is still running when `domain-create-on-disk` fires, `collect_done_tasks(vm)` leaves `[remove_task]` in `self.vm_tasks[vm.name]`, so `if not self.vm_tasks.get(vm.name):` treats a pending *remove* as a pending *update*.
     * Conversely, if `label_setter`'s `update_appmenus` *already finished* during `await self.storage.create()` (e.g. slow LVM under load), `collect_done_tasks(vm)` deletes `self.vm_tasks[vm.name]` (`:149`), so `if not self.vm_tasks.get(vm.name):` is `True` and **spawns yet another `update_appmenus(vm)`**!
   * **Bug B — Missing `offline_mode` guard and `klass == 'DispVM'` check:** Every background handler in `qubesappmenusext/__init__.py` (`:160,168,176,186,197,208,219,227,236`) guards `ensure_future` with `if vm.app.vmm.offline_mode: return`. Patch 0005 omits this guard and checks `getattr(vm, 'auto_cleanup', False)` without `vm.klass == 'DispVM'` (`dispvm.py:275` is currently the only class with `auto_cleanup`, but it should match `qubesappmenus/__init__.py:307`).
   * **Bug C — Secondary race with removal via `appmenus_init` (`qubesappmenus/__init__.py:630-637`):** If the DVM template has `default-menu-items` in `features` (and `menu-items` is not set on the disposable), `appmenus_init()` sets `vm.features['menu-items'] = src.features['default-menu-items']` over the Admin API, firing `on_feature_set_menu_items` (`qubesappmenusext/__init__.py:216-224`) which appends a *new* task to `self.vm_tasks[vm.name]`. In `collect_pending_tasks()` (`:124-129`), `tasks = self.vm_tasks[vm.name]` is snapshotted before `await asyncio.gather(*tasks)` and then `del self.vm_tasks[vm.name]` deletes any newly appended task unawaited, allowing it to race `remove_appmenus()` during rapid disposable failure/removal and leave an empty `~/.local/share/qubes-appmenus/dispXXXX` directory behind.
   * **Better Fix:** Skip `vm.klass == 'DispVM' and getattr(vm, 'auto_cleanup', False)` across `qubesappmenusext` handlers (including `remove_from_disk` when no appmenus exist), eliminating **all 3–5 wasted dom0 `runuser` + `sh -l` + `qvm-appmenus` + `xdg-desktop-menu` runs** per disposable lifecycle instead of merely backgrounding one of them.

---

### Focus (4) / F4 & Patch 0002 — Linux `arch/x86/xen/time.c` (`calibrate_cpu = xen_tsc_khz`)

**Verdict: CONFIRMED-WITH-CORRECTIONS (67 ms real-HW cost and ~100k VM-exit mechanism verified against upstream `v7.3.7`; Patch 0002 misses Xen PV stubdomains because it modifies `xen_hvm_init_time_ops()` instead of `xen_init_time_common()`).**

1. **Exact Upstream `v7.3.7` Verification (`qubes-linux-kernel@44b9a3c5`):**
   * `qubes-linux-kernel/version` is **`7.3.7`** (the report cited `v6.18` line numbers from its `kernel-src/` snapshot; real-HW `disp4869` runs `7.3.4-1.qubes.fc41.x86_64`).
   * Fetched single raw files for `v7.3.7` directly from `git.kernel.org` (`arch/x86/xen/time.c`, `arch/x86/kernel/tsc.c`, `arch/x86/kernel/kvmclock.c`, `arch/x86/xen/enlighten_{hvm,pvh,pv}.c`, stored under `vm-lifecycle/verify-gemini/`).
   * In `v7.3.7`:
     * S. Christopherson's hypervisor-TSC-hooks series has **not** merged; `xen_init_time_common()` (`time.c:566-574`) still sets `x86_platform.calibrate_tsc = xen_tsc_khz;` without setting `x86_platform.calibrate_cpu`.
     * `#ifdef CONFIG_XEN_PVHVM` around `xen_hvm_init_time_ops()` was removed in `7.x`; Patch `0002` still applies cleanly to `v7.3.7` `arch/x86/xen/time.c` at line 634 (offset +2 lines).
2. **Verification of the ~100,000 Port-Read Claim (`tsc.c:520-626, 899-911, 1442-1516`):**
   * In `setup_arch()`: `init_hypervisor_platform()` runs right before `tsc_early_init()`.
   * `tsc_early_init()` -> `determine_cpu_tsc_frequencies(true)` -> `cpu_khz = x86_platform.calibrate_cpu()` (`native_calibrate_cpu_early()`).
   * Why `cpu_khz_from_cpuid()` and `cpu_khz_from_msr()` both return `0` even on modern Intel hardware: verified on `disp4869` (`Intel Core Ultra 7 270K Plus`, model `198`), `/proc/cpuinfo` reports `cpuid level : 13` (`0xd`) — Xen's guest CPUID policy caps basic leaves at `0xd`, hiding leaf `0x16` (`CPUID_LEAF_FREQ`) and leaf `0x15`, and `cpu_khz_from_msr()` only applies to legacy Family-6 models (and AMD always returns `0`).
   * `has_legacy_pic()` is `true` during `tsc_early_init()` because `legacy_pic` is `&default_legacy_pic` until `probe_8259A()` runs later in `init_IRQ()`.
   * Exact I/O port instructions in `quick_pit_calibrate()` (`tsc.c:567-625`) when port `0x42` reads `0xff` (no PIT in PVH):
     * Setup: `inb(0x61)` + `outb(..., 0x61)` + `outb(0xb0, 0x43)` + `2 × outb(0xff, 0x42)` = `1 inb + 4 outb`.
     * `pit_verify_msb(0)` (`:590`): `2 inb(0x42)`.
     * `pit_expect_msb(0xff, &tsc, &d1)` (`:592`): `inb(0x42) == 0xff` is true on all `50,000` loop iterations (`50,000 × 2 = 100,000 inb(0x42)`), returning `count > 5` (`50000 > 5` = true).
     * Loop `i = 1`, `pit_expect_msb(0xfe, &delta, &d2)` (`:594`): fails on `count = 0` (`2 inb(0x42)`), breaks out, logs `"Fast TSC calibration failed\n"`.
     * **Total: `100,005 inb` + `4 outb` = `100,009` I/O-port VM exits.**
   * Then `tsc_khz = x86_platform.calibrate_tsc()` (`xen_tsc_khz()`) runs, and `tsc.c:1466-1467` (`else if (abs(cpu_khz - tsc_khz) * 10 > tsc_khz) cpu_khz = tsc_khz;`) sets `cpu_khz = tsc_khz` (`0` vs `tsc_khz` differs by 100% > 10%)!
   * Real-HW `disp4869` `dmesg` verified directly:
     ```text
     [    0.000004] HVMOP_pagetable_dying not supported
     [    0.067232] tsc: Fast TSC calibration failed
     [    0.067235] tsc: Detected 3686.398 MHz processor
     ```
     Exact real-HW cost on Arrow Lake: **67.228 ms** per PVH qube boot.
3. **Hypervisor Precedent & Frequency Correctness Across PV / PVH / HVM / dom0 / Stubdomain:**
   * **Precedent in `v7.3.7`:** Confirmed all five set `calibrate_cpu` to the exact same function as `calibrate_tsc`: KVM (`kvmclock.c:346-347`), VMware (`vmware.c:422-423`), Hyper-V (`mshyperv.c:576-577`), ACRN (`acrn.c:32-33`), Jailhouse (`jailhouse.c:213-214`).
   * **PVH & HVM domUs:** `xen_tsc_khz()` (`arch/x86/xen/time.c:41-48`) computes `pvclock_tsc_khz(&HYPERVISOR_shared_info->vcpu_info[0].time)` and sets `X86_FEATURE_TSC_KNOWN_FREQ`. Note that in Patch 0002 it is placed *after* the early-return guards in `xen_hvm_init_time_ops()` (`!xen_have_vector_callback`, `!xen_feature(XENFEAT_hvm_safe_pvclock)`, `!__this_cpu_read(xen_vcpu)` when `vcpu >= MAX_VIRT_CPUS` on kexec, `:613-634`), so it cannot NULL-dereference `shared_info` on kexec. On HVM domUs (which *do* have an emulated PIT in the stubdomain's QEMU), Patch 0002 also avoids up to 50 ms of cross-domain IOREQ PIT port reads to the stubdomain!
   * **MISSED SCOPE — Qubes's Linux PV Stubdomain (`qubes-vmm-xen-stubdom-linux`) & PV domUs:**
     * Checked `qubes-vmm-xen-stubdom-linux/linux/config/10-xen:5` (`CONFIG_XEN_PV=y`) and `Makefile.vars:2` (`LINUX_VERSION := 6.18.62`). The stubdomain boots via **`enlighten_pv.c:230` -> `xen_init_time_ops()` -> `xen_init_time_common()`**, **NOT** `xen_hvm_init_time_ops()`!
     * Checked live lab `/var/log/xen/console/guest-sys-net-dm.log-20261206.gz`:
       ```text
       Hypervisor detected: Xen PV
       tsc: Fast TSC calibration failed
       tsc: Detected 2699.972 MHz processor
       ```
       Because an unprivileged 64-bit PV stubdomain runs in ring 3 without I/O port permissions on `0x42`/`0x43`/`0x61`, every `inb(0x42)` faults `#GP(0)` into Xen (`guest_io_read()` -> `0xff`), executing the **exact same 100,009 `#GP` hypervisor traps on every HVM qube/NetVM/USBVM start**!
     * Checked live lab `dom0` (`Xen PV`): `[3.557320] Xen PV: Detected 10 vCPUS` -> `[3.557325] tsc: Fast TSC calibration failed` (5 µs in KVM because dom0 has I/O port privilege and KVM's PIT ticked past `0xff` in <5 reads; however, on modern bare-metal AMD or PIT-less PCH hardware where port `0x42` reads `0xff` and CPUID leaf `0x16` is absent, PV dom0 can also hit the 100,009-read loop!).
     * **Recommended improvement to Patch 0002:** Place `x86_platform.calibrate_cpu = xen_tsc_khz;` inside **`xen_init_time_common()`** (`arch/x86/xen/time.c:573`, right below `x86_platform.calibrate_tsc = xen_tsc_khz;`) — both callers (`xen_init_time_ops()` at `enlighten_pv.c:230` and `xen_hvm_init_time_ops()` at `time.c:636`) have already initialized `HYPERVISOR_shared_info` and `vcpu_info[0]` — and apply the patch to **both** `qubes-linux-kernel` and `qubes-vmm-xen-stubdom-linux`. (On bare-metal Intel PV dom0 where CPUID leaf `0x16` is exposed, `cpu_khz` used for `/proc/cpuinfo` nominal MHz would then match `tsc_khz`, e.g. `3686.398 MHz` instead of `3700.000 MHz`, matching AMD PV dom0 and KVM; `loops_per_jiffy` and `cyc2ns` already use `tsc_khz` regardless.)
   * **Security:** Pure guest/stubdom boot calibration skip; resulting `cpu_khz` and `tsc_khz` are identical to post-failure fallback today. Zero security risk.

---

### Focus (5) / F7 & Patch 0003 — LVM `reset_cache_coro()` Sharing & udev Block Storm

**Verdict: CONFIRMED-WITH-CORRECTIONS (Process/LVM counts and concurrent-start coalescing logic confirmed; shutdown savings overstated due to sequential redundant `reset_cache_coro()` calls in `private.stop()`, plus minor sync `reset_cache()` race).**

1. **Counts & Test Re-Run Verification:**
   * Re-ran `analyze.py` on `raw/boot0`, `raw/shut0`, `raw/cycle1/start1`, `raw/disp1`: all LVM, `blkdiscard`, and udev-spawned process counts in F7's table match the raw traces (`boot0`: 3 `lvcreate`, 3 `lvs`, 156 udev procs / 49 script runs; `shut0`: 2 `lvrename`, 2 `lvremove`, 2 `blkdiscard`, 5 `lvs`, 167 udev procs / 43 script runs; `disp1`: 3 `lvcreate`, 3 `lvremove`, 3 `blkdiscard`, 6 `lvs`, 361 udev procs).
   * Re-ran `pytest` on `patches/work/test_lvm_cache.py` against `ca-pre` and `ca-post`:
     * Pre-fix (`ca-pre`): **4 failed, 3 passed** (`calls == 3, 5, 10`, plus stale-overwrite failure `assert 1 == 2` in `test_final_cache_not_older_than_last_change`).
     * Post-fix (`ca-post`): **7 passed**.
     * `diff -ru ca-pre ca-post` confirms no source files other than `qubes/storage/lvm.py` were modified.
2. **Adversarial Concurrency Analysis of Patch 0003:**
   * **Concurrent starts / multi-qube starts / failures / cancellations:**
     * `requested_after = _reset_cache_started` is read *before* `async with _get_reset_cache_lock():` (no `await` in between).
     * A waiter skips running `init_cache_coro()` **only** if `_reset_cache_done > requested_after`, which strictly proves that another task incremented `_reset_cache_started` (`seq = _reset_cache_started > requested_after`), invoked `init_cache_coro()` *after* this caller's LVM mutation had already returned, and **completed without exception** (`_reset_cache_done = seq`).
     * If an in-flight `init_cache_coro()` raises `StoragePoolException` or is cancelled via `asyncio.CancelledError` (`cancel_start()`), `_reset_cache_done` is **not** updated (`_reset_cache_done <= requested_after` for all waiters that arrived during or after the failed run), so the next waiter properly runs a fresh `init_cache_coro()`.
     * Serialization under `_get_reset_cache_lock()` also fixes an actual pre-existing bug in upstream `lvm.py:1002-1004` where two overlapping `init_cache_coro()` calls could finish out of order and leave `size_cache` with the older `lvs` snapshot.
   * **Correction 1 — Shutdown `lvs` count is mostly sequential (`lvm.py:512, 516, 835`):**
     * `Storage.stop()` (`qubes/storage/__init__.py:864-872`) runs `vol.stop_encrypted(...)` concurrently across `root`, `private`, and `volatile`.
     * However, inside `private.stop()` (`lvm.py:822-836` -> `_commit()` `:500-523`), **`private` alone executes THREE sequential `reset_cache_coro()` calls**:
       1. `lvm.py:511-512`: `rename private private-<ts>-back` -> `await reset_cache_coro()`
       2. `lvm.py:515-516`: `rename private-snap private` -> `await reset_cache_coro()`
       3. `lvm.py:522-523`: `await self._remove_revisions()` (a no-op when revisions <= `revisions_to_keep`) -> `return True` (`changed = True`) -> `lvm.py:834-835` `finally: if changed: await reset_cache_coro()`!
     * Look at `raw/shut0` timeline (`+8.211 lvrename private-snap -> private`, `+8.427 lvs`, `+8.475 lvs`): `:835` runs a **completely redundant sequential `lvs` immediately after `:516` with zero LVM mutations in between**, and Patch 0003 does **not** coalesce it because `:516` already completed (`_reset_cache_done == requested_after`). (`_commit` callers at `:597, :639, :677` do the exact same double `reset_cache_coro()`!)
   * **Correction 2 — Synchronous `reset_cache()` / `refresh_cache()` (`lvm.py:997-1010`) bypasses sequence tracking:**
     * `ThinPool.usage` (`:205`) and `ThinVolume.usage` (`:882`) call synchronous `refresh_cache()` -> `reset_cache()` when `size_cache_time + 30 < time.monotonic()`. If `reset_cache()` runs while an async `init_cache_coro()` is suspended at `await`, `reset_cache()` synchronously updates `size_cache` with newer LVM data, and when the older `init_cache_coro()` finishes it overwrites `size_cache` with older data. `reset_cache()` should also bump `_reset_cache_started` / `_reset_cache_done` (and `reset_cache_coro()` should only assign `size_cache` if `_reset_cache_done < seq`).
   * **Security:** Metadata-read cache only; volume creation, snapshot isolation, `blkdiscard -p 1G` before `lvremove`, and udev `udev-block-add-change` in-use filtering are untouched. Report rightly warns **not** to naively drop udev `change` rules.

---

### Remaining Findings (F5, F6, F8, F9 & "Checked, no problem found")

* **F5 (`qubesd` blocked during `libvirt` `createWithFlags` / `resume`) — CONFIRMED-WITH-CORRECTIONS:**
  * Code at `qubes-core-admin@73933dd qubes/vm/qubesvm.py:1593-1602, 1665-1666` and lab `qping` stalls (`1.196s` in `start1`, `21.5s` in `disp1` when `sys-firewall` vif timed out) are accurate and properly marked lab-only.
  * **Correction on proposed fix:** Running `self.libvirt_domain.createWithFlags(...)` in `asyncio.to_thread(...)` is **not** enough on its own. Inside `virtxend`, `libxlDomainStart` holds `virDomainObjLock(vm)` for the entire domain build (including block/vif hotplug scripts). Any concurrent Admin API query on `qubesd`'s main thread that touches `vm.get_power_state()` / `vm.is_running()` -> `self.libvirt_domain.state()` / `isActive()` will block the main asyncio thread waiting for `virDomainObjLock(vm)` in `virtxend` (the exact lock documented in `bc93a9b`, `qubesvm.py:1665-1667`), and concurrent multi-thread use of `libvirt_conn` must also be audited against `qubes-core-libvirt`'s asyncio event integration. `get_power_state()` would need to return cached `'Transient'` without calling libvirt while `startup_lock` / domain creation is in progress.

* **F6 (`qvm-shutdown` of a slow guest freezes `qubesd` on R4.3) — CONFIRMED:**
  * Verified in `/srv/qubes-lab/repos/qubes-core-admin` (`origin/release4.3` is at `16d5a733 version 4.3.53`, matching lab `qubes-core-dom0-4.3.53-1.fc41.noarch`), while commit `bc93a9b3a430` (*"Avoid hanging qubesd on unresponsive domU shutdown"*) is only on `main` (4.4). Lab `raw/cycle1/shut1` `qping` confirms `43.628s` `qubesd` freeze. Clean backport candidate for `release4.3`.

* **F8 (`Persistent=true` timers catch up at boot and delay preloaded disposables) — CONFIRMED-WITH-CORRECTIONS:**
  * Verified on real-HW `disp4869`: Fedora ships `Persistent=true` on `unbound-anchor.timer`, `raid-check.timer`, `fstrim.timer`, `logrotate.timer`, and `fwupd-refresh.timer`.
  * **Important distinction missed by report:**
    1. `unbound-anchor.timer` and `raid-check.timer` have **no `RandomizedDelaySec=`**, so whenever template stamps in `/var/lib/systemd/timers/` are stale (>1 day / >1 week), they trigger immediately at `timers.target` during boot, keeping a `Type=oneshot` job in PID 1's job table and delaying `systemctl --wait is-system-running` (`qubes.WaitForRunningSystem`, awaited by `dispvm.py:684` before pausing a preloaded disposable). Note that `unbound-anchor`'s **12.0–12.4 s** runtime happens specifically in **offline (`netvm=None`) or DNS-blocked** qubes (DNS timeout); in networked `disp4869` it took **63 ms** (`Nov 30 00:00:09.959` -> `00:00:10.023`).
    2. By contrast, `fstrim.timer` has `RandomizedDelaySec=100min` and `logrotate.timer` has `RandomizedDelaySec=1h`, so they almost never fire during the boot window.
    3. **Regression in F8's primary proposed fix:** Adding `ConditionPathExists=/run/qubes/persistent-full` to `fstrim.service` and `logrotate.service` **breaks periodic thin-pool TRIM of `/rw` (`/dev/xvdb`) and `/` (`/dev/mapper/dmroot`) and log rotation in long-running AppVMs, NetVMs, and disposables**! Verified on real-HW `disp4869` (up 9 days): `fstrim.service` trimmed **8.4 GiB on `/rw` (`/dev/xvdb`) and 11.9 GiB on `/`** (`Nov 29 22:34:54`).
    4. **Correct fix:** Disable `raid-check.timer` in `75-qubes-vm.preset` (Qubes VMs never manage mdraid health), disable or condition `unbound-anchor.timer` (or add `ConditionPathExists=/run/qubes/persistent-full` *only* to `unbound-anchor` since `/var/lib/unbound/root.key` is volatile), and at most set `Persistent=false` on `fstrim.timer`/`logrotate.timer` so long-running AppVMs/NetVMs still run them on schedule.

* **F9 (Small items) & "Checked, no problem found" — CONFIRMED:**
  * Checked `qubes.WaitForSession:10-12` (0.1 s poll), `qubesvm.py:2411-2435` (`runuser` in `start_daemon`), `qubes-set-monitor-layout:13` (0.1 s `xrandr -q` poll), `raw/preuse1.journal` (`Task exception was never retrieved` when `preload-dispvm-max` was deleted mid-refill), `lvm.py:562-563` (`ThinVolume.remove` early return), and `raw/tstart1.execs.txt` counts (`qubesdb-read`, `modprobe`, `mount`, `cdrom_id`). All verified accurate.
