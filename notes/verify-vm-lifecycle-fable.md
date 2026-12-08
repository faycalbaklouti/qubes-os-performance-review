# Adversarial verification of `notes/vm-lifecycle.md` (verifier: anthropic/claude-fable-5-2, tag `fable`)

Date 2026-12-08, 01:30-02:10 UTC. Working files, raw live traces and scripts:
`/srv/qubes-lab/runs/perf-broad-20261208/verify-vm-lifecycle-fable/`.

## What I actually did (evidence tiers, keep them apart)

| tier | what |
|---|---|
| source | Read every cited file at the commits in `upstream-commits.txt`, plus the **release4.3** branches (the report only read `main`, which is 4.4 development: core-agent `main`=4.4.2 vs `release4.3`=4.3.48, desktop-linux-common 4.4.0 vs 4.3.1, core-admin 4.3.53 on release4.3). Fetched Linux **v7.3.7** (the version in `qubes-linux-kernel/version`; the report read v6.18) as single raw files from git.kernel.org stable into `k737/`, and Linus' master (7.4-rc6) `time.c`/`kvmclock.c`. |
| real hardware (my own disposable `disp4869`, Qubes 4.3, PVH, kernel 7.3.4, core-agent 4.3.48, gui-agent 4.3.21, systemd 259) | Re-read the same journal/dmesg/proc the report used; added a 100 000-read microbenchmark of I/O port 0x42, a parse of the autostart directory order, signal/env/cgroup of the running fork server, timer units. |
| live lab functional A/B (lab only, n=1 per configuration) | Throwaway template clone `pb-verify-t` + AppVM `pb-verify-1` (Fedora 44, same agent versions as the real machine), patches 0001 and 0004 made selectable per boot by a kernel command line token (`pbv-edit.py`; logic-equivalent to the patches, not the literal patch files). 4 boots: baseline, patched, patched + `custom-persist`, baseline + `custom-persist`. Both qubes removed afterwards, dom0 temp files removed. Traces: `live-A-baseline.txt`, `live-B-patched.txt`, `live-CD-custom-persist.txt`. |
| model | Re-ran the report's pytest for patch 0003 (pre 4 failed/3 passed, post 7 passed: reproduced) and my own randomized stress (`stress_lvm.py`, 1200 runs with cancellations and failures). |
| not done | No kernel build (patch 0002 is dry-run only). Nothing tested on Debian/Whonix templates, on a real dom0, or in a live qubesd (0003, 0005). No timing claim from the lab should be used. |

## Verdict table

| # | Finding / patch | Verdict |
|---|---|---|
| F1 / 0004 | fork server started late; start it from `qubes-session` | Finding **CONFIRMED-WITH-CORRECTIONS**; patch **as written has a regression** (SIGINT/SIGQUIT ignored in everything started through qrexec) - fix is one line |
| F2 / 0005 | disposable creation awaits app-menu generation | **CONFIRMED-WITH-CORRECTIONS**: the awaited work is a functional no-op for these disposables, so the better fix is to skip it, and the security question is moot |
| F3 / 0001 | obsolete `daemon-reload` in `mount-dirs.sh` | **CONFIRMED** (source + history + real-HW journal + live lab pre/post incl. custom-persist); one overstatement about history corrected |
| F4 / 0002 | PVH kernel spends ~100k port reads on a non-existent PIT | **CONFIRMED-WITH-CORRECTIONS** (wrong kernel version read, patch misses the PV stubdomain/dom0, one corner-case WARN, patch not built) |
| F5 | qubesd blocked during `createWithFlags` | **CONFIRMED** on source (both branches); numbers lab only |
| F6 | 4.3: `qvm-shutdown` blocks qubesd | **CONFIRMED** on source (release4.3 still calls `libvirt_domain.shutdown()`); 43.6 s is a starved-lab number |
| F7 / 0003 | LVM `lvs` after every step; refresh sharing | Patch logic **CONFIRMED correct** (model tier); impact **DOWNGRADED**: saves one ~50 ms `lvs` process per start and no latency |
| F8 | `Persistent=true` timers catch up at boot | **CONFIRMED-WITH-CORRECTIONS**: mechanism and timer config confirmed on real HW, cost is lab only; the proposed `ConditionPathExists` drop-in would stop log rotation in long-running service qubes - use `Persistent=false` |
| F9 | small items | **CONFIRMED** where checked (WaitForSession poll loop); no impact claims to correct |

Also found: the report says the failed disposable run was cleaned up, but **`disp8320` still exists in the lab** (`qvm-ls`: DispVM, Halted, `auto_cleanup=True`, no LVs left, appmenus dir `~/.local/share/qubes-appmenus/disp8320` still there). I did not touch it (not mine).

---

## F3 / patch 0001 - `systemctl daemon-reload` in `mount-dirs.sh`: CONFIRMED

Code and history (blobless clone `cal.git`):
* `vm-systemd/mount-dirs.sh:50` is identical on `main` and `release4.3` (4.3.48).
* `91d312ae` (2025-01-26) added the reload together with runtime drop-ins `/run/systemd/system/{home,usr-local}.mount.d/30_qubes.conf`; `0a8274bd` (2025-02-27) replaced the drop-ins by flag files + `ConditionPathExists=!` in `home.mount`/`usr-local.mount`. Verified by `git show` of both.
* R4.2 (`release4.2:vm-systemd/mount-dirs.sh`) has no reload.

Correction to the report's reasoning: it implies the pre-reload behaviour is known-good history. It is not: `6e7bed0` (mount units), `91d312a` (reload) and `0a8274bd` (flag files) all first shipped in the same tag `v4.3.19`, so **no released agent ever ran the mount-unit design without the reload**. "Nothing depends on it" therefore had to be shown, not inferred:

What could depend on a reload at that point, and what I found:
1. Runtime unit files/drop-ins written before it: none. `qubes-sysinit.sh`, `qubes-early-vm-config.sh`, `init/*.sh`, the dracut init in linux-utils write nothing under `/run/systemd` or `/etc/systemd`. The only runtime drop-ins in the agent (`network/update-proxy-configs:122-143,201-210`, packagekit / gnome-software) are written from `misc-post.sh`, long after `mount-dirs`, so they never benefited from this reload. `setup-minimal-vm:39` does its own reload.
2. Generators that would give a different result once `/rw` is mounted: none shipped by Qubes (no system generator in core-agent, gui-agent, qrexec, linux-utils, or the Whonix sources in `src/whonix`). Real HW: the generator outputs that exist (`rw.mount`, `efi.automount`, zram) were already in use before the reload (`Set up automount efi.automount` at 21:53:25.468, reload at 25.852).
3. bind-dirs: runs in `qubes-bind-dirs.service`, `After=qubes-mount-dirs.service home.mount usr-local.mount`, i.e. after the reload; units bound into `/etc/systemd/system` were never picked up by it.
4. `/usr/local/lib/systemd/system`: `/usr/local` is bound by `usr-local.mount`, which is ordered after the script, so the reload never saw it.
5. custom-persist: the flag files are created by the script, and `home.mount`/`usr-local.mount` are `After=` it; conditions are evaluated at start.
6. Exit status: old line and `exit 0` both always end with status 0 (also without systemd).

Live lab A/B (`live-*.txt`), same AppVM, only the reload differs:

```
A baseline : Reload requested ... (unit qubes-mount-dirs.service) / Reloading finished in 343 ms
             is-system-running: running, failed units: none, 252 units, list md5 d35d5898...
B no reload: (no reload line) is-system-running: running, failed units: none, 252 units, md5 d35d5898...   <- identical unit/state list
             /home <- /dev/xvdb[/home], /usr/local <- /dev/xvdb[/usrlocal] in both
C no reload + custom-persist: home.mount/usr-local.mount "skipped, unmet condition check ConditionPathExists=!...",
             /home and /usr/local stay on dmroot, flags present, unit list md5 a67f50f7...
D baseline  + custom-persist: same mounts, same md5 a67f50f7..., reload 317 ms
```

Real-HW cost re-read: `Reload requested` 21:53:25.852 -> `Reloading finished in 111 ms`; PID 1 is blocked for that time, on the path to `local-fs.target`. n=1 boot.

Residual risk (low, state it): a user who symlinked a unit from the template into `/rw/config` and starts it from `rc.local` without their own `daemon-reload` only works on 4.3 because of this accidental reload (it never worked on 4.2). Not tested: Debian/Whonix templates, ephemeral-storage disposables (reasoned only: `rw.mount` is satisfied from mountinfo either way), non-systemd init.
Security: none; qube-internal, custom-persist semantics shown unchanged.

## F1 / patch 0004 - fork server from `qubes-session`: finding holds, patch needs a fix

Confirmed:
* `qubes-session` lines 54-65 are identical on `main` and `release4.3` (gui-agent 4.3.21); `qubes.WaitForSession:10-12` polls for the socket.
* Real HW arithmetic re-done from the journal and socket ctime: target 21:53:30.155, socket 30.654 (+0.499 s), `qubes.StartApp` 30.838. n=1.
* Lab (lab only): socket appears 2.95 s / 1.28 s after `qubes-graphical-session.target` unpatched, 0.07 s / 0.13 s patched. One fork server, one listener, no double start; `NotShowIn` honoured.
* Session/environment, live pre vs post: same cgroup (`user-1000.slice/session-3.scope`), same SELinux context (`unconfined_t`), same `XDG_SESSION_ID`, `XDG_RUNTIME_DIR`, `DBUS_SESSION_BUS_ADDRESS`; the only environment difference is that `GIO_LAUNCHED_DESKTOP_FILE_PID` disappears (diff of variable names, `live-A-units-env.txt` vs `live-B-patched.txt`). Parent is PID 1 in both cases.

Corrections:
1. **Regression in the patch as written (demonstrated live).** `cmd &` in a non-interactive bash gives the child SIGINT and SIGQUIT ignored (POSIX). `qrexec-fork-server` only resets SIGCHLD/SIGPIPE before exec (`agent/qrexec-fork-server.c:44-45`), so every process started through qrexec in the session inherits it:
   ```
   baseline: fork server SigIgn 0000000001011000 ; command via qrexec SigIgn 0000000001000000 ; python SIGINT handler: default_int_handler
   patched : fork server SigIgn 0000000000011006 ; command via qrexec SigIgn 0000000000000006 ; python SIGINT handler: 1 (= SIG_IGN)
   ```
   Effect: `kill -INT`/`timeout -s INT`, shell `trap ... INT`, Python `KeyboardInterrupt`, Jupyter "interrupt kernel", IDE stop buttons stop working for programs started from the menu or `qvm-run` (terminal emulators reset signals for their own children, so Ctrl+C inside a terminal mostly survives). The report's "same environment" claim is therefore wrong for signal dispositions. (Today's path leaks Python's SIGXFSZ-ignore instead; harmless.)
   Fix, verified live (boot C: fork server `0000000000011000`, child `0000000000000000`, default Python handler): `( trap - INT QUIT; exec /usr/bin/qrexec-fork-server ) &`. Simpler and probably better, not tested: run it in the foreground without `&` - the binary forks into the background itself after creating the socket (`qrexec-fork-server.c:131-138`), so the socket exists when the line returns.
2. The report's note that the bare `wait` then waits on the fork server is **wrong**: it daemonizes (ppid 1, `sleep inf` is still reached in the patched boot).
3. "Started last" is inaccurate: `os.listdir` order is arbitrary; on the real machine it is entry 9 of 23. The delay is Python start-up (imports ~0.13 s warm) plus the entries before it.
4. Use `NotShowIn=X-QUBES;` (the convention of every other Qubes autostart file; `QUBES` is an unregistered name).
5. Behaviour changes to mention upstream: a user override of the entry (`~/.config/autostart/...` with `Hidden=true`, or `/etc/qubes/autostart/*.d`) no longer prevents the start; on Debian the `.desktop` file is a conffile, so a locally modified copy would be kept and a second fork server would start (it unlinks and re-binds the socket, `libqrexec/unix-server.c:37-49`).
6. 0.5 s is an upper bound from one boot; the Python autostart pass still competes for the same 2 vCPUs. Not measured post-patch on real hardware.

Non-GUI qubes: `qubes-session` is not run and `WaitForSession` skips the socket wait when `/qubes-gui-enabled` is not `True`; unchanged (source only). GuiVM (`guivm-gui-agent`): exits at line 36 before the new line; xfce4-session still starts the entry (source only).
Security: qube-side only, dom0 unchanged; no invariant touched. With correction 1 applied I found no change to the session, D-Bus address, PAM/logind session or SELinux context.

## F2 / patch 0005 - app menus for disposables: finding holds, but the work is a no-op

Confirmed on source for `main`, `release4.3` and the lab's installed 4.3.1: `create_on_disk` awaits `update_appmenus` (`qubesappmenusext/__init__.py:112-114`); `gen_disposable` awaits `create_on_disk` (`dispvm.py:1003-1012`); the label clone schedules a second run. Arithmetic: 979.755-978.794 = 0.961 s, 192.691-191.710 = 0.981 s; journal shows two `Updating appmenus for 'disp8320'` in the same second. Lab only; real dom0 cost unmeasured.

Correction that changes the conclusion: for exactly these qubes the update does nothing useful.
`qubesappmenus/__init__.py:305-308` (`appmenus_create`) and `:541-544` (`appicons_create`) return early for `features['internal']` and for `klass == 'DispVM' and auto_cleanup`. So `qvm-appmenus --update --force dispNNNN` only creates the directory `~/.local/share/qubes-appmenus/dispNNNN` (`appmenus_init`) and runs `xdg-desktop-menu forceupdate`. Verified in the lab dom0: that directory exists for `disp8320` and there is no `disp*` entry in `~/.local/share/applications`.

Consequences:
* Security question (missing or stale menu, race with removal): **moot**. No menu entry or icon is ever generated for an auto-cleanup disposable, so nothing can be stale; a late update can at worst leave an empty directory. Removal still waits for tracked tasks (`collect_pending_tasks`, `:151-156`). No policy, label or border involvement. Named disposables (`auto_cleanup=False`) keep the awaited path.
* Better minimal fix than 0005 (proposal, **not tested**): return early from `update_appmenus` in the extension for `klass == 'DispVM' and auto_cleanup`, which removes all 3-5 dom0 runs per disposable instead of only the wait. Check first that nothing reads the per-disposable directory.
* 0005 as written is logically fine (applies to release4.3; background task is tracked; `py_compile` only), but it leaves the pointless processes running concurrently with the domain build, so the saving is less than the measured 0.96 s.
* No upstream issue or PR found for this (GitHub search, unauthenticated).

## F4 / patch 0002 - PIT calibration in PVH guests: CONFIRMED-WITH-CORRECTIONS

Checked against Linux v7.3.7 (`k737/`):
* `arch/x86/xen/time.c:566-574`: Xen sets only `x86_platform.calibrate_tsc`; `:601-643` `xen_hvm_init_time_ops()`. `arch/x86/kernel/kvmclock.c:346-347` sets both hooks to the same function (KVM precedent confirmed). Linus' master (7.4-rc6) is unchanged for Xen.
* `arch/x86/kernel/tsc.c:899-911` -> `quick_pit_calibrate()` `:557-646`; `pit_expect_msb()` `:527-546` loops 50 000 times with 2 `inb` each. With a port that always reads 0xff the first call runs all 50 000 iterations and the second fails at once: about **100 010 port accesses**, then "Fast TSC calibration failed". Claim confirmed.
* The guard `has_legacy_pic()` is true at that point: default `legacy_pic` is `default_legacy_pic` (`i8259.c:445`), switched only in `probe_8259A()` (`:342`) at IRQ init; `setup.c:1019-1021` runs `init_hypervisor_platform(); tsc_early_init();`.
* `cpu_khz_from_cpuid()` (`tsc.c:726-741`) needs CPUID leaf 0x16; my real-HW qube reports `cpuid level: 13`, so it returns 0 (AMD always 0).
* Frequency: with the PIT failing, `determine_cpu_tsc_frequencies()` (`:1442-1470`) already sets `cpu_khz = tsc_khz` from Xen, so for PVH the result is identical after the patch. Real HW: `tsc: Detected 3686.398 MHz processor`, `cpu MHz 3686.398`.

Real hardware, re-observed and extended:
```
[    0.000004] HVMOP_pagetable_dying not supported
[    0.067232] tsc: Fast TSC calibration failed            (PVH, kernel 7.3.4)
port 0x42 x100000 via /dev/port: 101.9-111.0 ms, /dev/zero baseline 18.6-21.0 ms -> 0.83-0.92 us per read, value always 0xff
```
So 67 ms is consistent with ~100k exits of ~0.7 us. Lab values 14.6 / 23.9 / 16.0 / 258.5 / 336.2 s re-read from the dom0 console logs: correct, lab only.

Corrections:
1. The report read v6.18; Qubes ships 7.3.7. The code is the same and the patch applies with a 2-line offset (`patch --dry-run` only - **not built, not booted**).
2. **The patch does not cover PV.** It only touches `xen_hvm_init_time_ops()`. The lab logs show the same failure in the PV Linux stubdomain of every HVM qube (`guest-sys-net-dm.log`: `Linux version 6.6.44-xen-stubdom`, `Hypervisor detected: Xen PV`, `tsc: Fast TSC calibration failed`) and in PV dom0. Whether the stubdomain pays the full 100k loop on real hardware is **unverified** (no timestamps in that log). Setting the hook in `xen_init_time_common()` would cover PV, PVH and HVM; the stubdomain kernel is a separate package.
3. HVM guests (sys-net, sys-usb): Xen emulates the PIT, the lab log shows the failure after 1.5 ms, so there is little to gain; there `cpu_khz` changes from a PIT measurement to Xen's value (same as `tsc_khz`, harmless).
4. Corner case for upstream: if `xen_hvm_init_time_ops()` is delayed (boot on vcpu >= 32 after kexec, called again from `smp_hvm.c:24`) a PVH guest reaches `tsc_init()` with `tsc_khz == 0` and the new hook trips `WARN_ON(x86_platform.calibrate_cpu != native_calibrate_cpu)` (`tsc.c:1455`). Not a Qubes configuration.
5. The cited series is now at v6 (Sean Christopherson, 2026-08-06, "x86: Try to wrangle PV clocks vs. TSC"); I read 11/51: Xen gets `x86_init.hyper.get_tsc_khz` only while KVM/Hyper-V/VMware/ACRN/Jailhouse also get `get_cpu_khz`, so the report's statement that the loop would remain is right. 15/51 removes `x86_platform.calibrate_cpu`, so patch 0002 would have to be redone as `get_cpu_khz = xen_tsc_khz` once that lands. Not merged in 7.4-rc6.

Security: none found. Guest kernel only; no new input from Xen (the same pvclock value is already authoritative); no dom0/Xen change.

## F7 / patch 0003 - sharing `lvs` refreshes: logic correct, impact downgraded

* `reset_cache_coro()` has the same body on `main` and `release4.3` (patch applies at offset -14).
* Correctness under concurrency: a caller skips only if a refresh with a sequence number greater than the count it saw at request time has completed, i.e. an `lvs` that started after its own LVM command returned. FIFO `asyncio.Lock`; a failed or cancelled refresh increments `started` but not `done`, so nobody reuses it. My stress run (300 seeds x 4 modes, 12 concurrent operations, random durations, 20 % failures, a third of the tasks cancelled mid-flight): 0 stale reads, no deadlock, never more than one `lvs` at a time, 8 122 calls instead of 15 899. Report's pytest reproduced exactly (pre 4 failed / 3 passed, post 7 passed). All of this is a model with a simulated `lvs`; **not run in a live qubesd**.
* Remaining gap (pre-existing, but the report's wording is too broad): the synchronous `reset_cache()`/`refresh_cache()` (`lvm.py:997-1010`, used by `usage`) is not covered, so an in-flight async `lvs` can still overwrite a newer synchronous result.
* **Impact downgrade.** From the report's own raw data (`raw/boot0.procs`): the three `lvs` start at 1.078 / 1.213 / 1.375 s and last 0.307 / 0.172 / 0.052 s - the first two are simply blocked behind the still-running `lvcreate` and all end at ~1.385 s. With the patch the storage phase ends at about the same time (one `lvs` of ~50 ms fewer). So 0003 saves roughly one short process per start and **no start or shutdown latency**; it does not address the "0.50 s start / 1.50 s shutdown" windows shown next to it in the table. The udev script storm is untouched (correctly left alone). My count of `udev-block-add-change` lines in the traces is 44 / 49 / 39 versus the report's 49-52 / 43 script runs: same order, not exactly reproduced.
* Security: metadata reads only; snapshots, commits, revision pruning and `blkdiscard` unchanged. No objection.

## F5, F6 - qubesd blocked: CONFIRMED on source

* F5: `createWithFlags(VIR_DOMAIN_START_PAUSED)` and `resume()` are plain synchronous calls in the coroutine on `main` (`qubesvm.py:1596`, `:1666`) and on release4.3 (`:1485`, `:1552`); only the qmemman request uses `asyncio.to_thread` (`:1573`). The 1.0-1.4 s and 21.5 s figures are lab only (the lab Xen runs with `sync_console`, which the report states).
* F6: release4.3 `qubesvm.py:1675` still calls `self.libvirt_domain.shutdown()`; `main:1925` uses `xl shutdown -F`. GitHub compare `release4.3...bc93a9b` = diverged, so the fix is not on the 4.3 branch. The 43.6 s was a CPU-starved guest; a healthy guest acknowledges at once, so the practical impact is limited to unresponsive guests.

## F8 - catch-up timers: CONFIRMED-WITH-CORRECTIONS

* Real HW (Fedora 44 based disposable): `unbound-anchor.timer`, `raid-check.timer`, `logrotate.timer`, `fstrim.timer` are all enabled with `Persistent=yes`, stamps in `/var/lib/systemd/timers/`. None fired at that boot (confirmed in the journal), as the report says. `qubes.WaitForRunningSystem` is `systemctl --wait is-system-running` (confirmed).
* The 12 s `unbound-anchor` run and the 13.9 s preload delay are lab observations in an offline qube; the report already says "consistent with, not proven".
* Fix correction: a `ConditionPathExists=/run/qubes/persistent-full` drop-in on the services would also stop `logrotate` (and `fstrim` of the persistent private volume) in long-running service qubes such as sys-net. Use `Persistent=false` on the timers for non-persistent-root qubes instead, so the jobs still run on schedule. Security: logs keep being rotated; no update-check timer involved.

## F9 - small items

`qubes.WaitForSession` 0.1 s poll loop and the `runuser` use in `start_daemon()` (`qubesvm.py:2427-2430`) confirmed on source. Nothing else re-measured.

## Lab hygiene

Created and removed: `pb-verify-t` (template clone, thin snapshot), `pb-verify-1` (AppVM, 400/1500 MB, no netvm). One qube running at a time, 5 boots, shut down from inside the guest (no `qvm-shutdown`), pool usage 29.70 % before, 29.04 % after. No existing qube, dom0 service or dom0 package touched. Leftover that is not mine: `disp8320` (see above).
