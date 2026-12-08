# vm-lifecycle — qube start, app launch, disposables, shutdown (Qubes OS 4.3)

Reviewer area: `vm-lifecycle`. Upstream code read at the commits in
`notes/upstream-commits.txt` (core-admin `73933dd`, core-admin-client `9bd168a`,
core-agent-linux `573c5c0`, core-qrexec `af10573`, gui-agent-linux `2ff799a`,
linux-utils `caf6beb`, desktop-linux-common `992d022`; Linux `v6.18` for kernel code).
Live lab = Qubes 4.3.2, qubes-core-dom0 **4.3.53** (older than core-admin main, see F6),
Xen 4.19.6, qube kernel 6.18.64. Real-hardware data = read-only logs of the reviewer's own
disposable `disp4869` (Qubes 4.3, Xen 4.19, qube kernel 7.3.4, Fedora 44 xfce template,
core-agent 4.3.48, gui-agent 4.3.21, qrexec 4.3.15).

Raw data, scripts, patches and tests: `aws:/srv/qubes-lab/runs/perf-broad-20261208/vm-lifecycle/`
(`raw/`, `patches/`, `patches/work/test_lvm_cache.py`, `analyze.py`, `vmlc-run.sh`, `vmlc-pidwalk.py`,
`vmlc-qping.py`, `vmlc-tracecount.py`, `vmlc-cycle.sh`). No PRs/issues were opened. No independent adversarial review
was run by this reviewer (no sub-agent tool available); every claim below states its evidence
tier so the parent can route it to the Fable/Gemini verifiers.

## Lab conditions (read before using any lab number)

* Nested Xen-on-KVM, and for most of this session the AWS host itself showed **52-54 % steal
  time** (`vmstat` `st` column) with the L1 qemu at ~960 % CPU; every guest showed 50-150 % CPU
  in `xentop`; other reviewers were running a `qvm-backup`, kernel builds and several
  throwaway qubes at the same time. Qube boots took 30-327 s; two starts, two
  `qvm-shutdown --wait` runs and the `default-dvm` disposable run failed on timeouts (kept in
  `raw/`, listed below). **All lab latencies are "lab only"**; counts (processes, LVM commands,
  execs, `qubesdb-read` calls) do not depend on the load.
* Lab deviations: Xen cmdline has `sync_console loglvl=all guest_loglvl=all` (synchronous serial
  printk, slows domain builds); lab default kernelopts add
  `systemd.journald.forward_to_console=1 ...max_level_console=debug` (the traced run used the
  stock `swiotlb=2048`); `default_dispvm` is **None**, so the dom0 feature
  `preload-dispvm-max=1` has no effect (the global value only applies to `default_dispvm`,
  `qubes/vm/mix/dvmtemplate.py:668-685`): **no preloaded disposables are configured in the lab**;
  `default-dvm` has no `preload-dispvm-max` of its own.
* Tools (read-only, no installs): `/proc` pid walker in dom0 (4 ms poll, every new process with
  start/exit time and parent), 0.2 s `xl list` poll, qubesd journal, a qubesd responsiveness
  probe (`admin.vm.property.Get` over `/var/run/qubesd.sock` every 20 ms), and in the throwaway
  qube the kernel tracepoints `sched_process_exec/fork` enabled through that qube's own
  `kernelopts` (`trace_event=...`), plus `systemd-analyze` and the journal.

## Ranked findings

| # | Finding | Evidence tier | Cost measured | Fix |
|---|---------|---------------|---------------|-----|
| F1 | The qrexec fork server, which every first GUI app waits for, is started last, by the generic Python XDG-autostart pass | real-HW journal + lab exec trace | **~0.5 s per first app launch in a fresh qube / non-preloaded disposable** (real HW) | `patches/0004` (agent side, not live-tested) |
| F2 | Creating a disposable waits for dom0 app-menu generation (`qvm-appmenus` via a login shell) before the qube is started; it is also run 2-3x per disposable | lab process trace | **0.96-0.98 s before "Starting qube"** for every disposable (lab only); 3-5 `qvm-appmenus` runs per disposable lifecycle | `patches/0005` (dom0 extension, not live-tested) |
| F3 | `qubes-mount-dirs` runs an obsolete `systemctl daemon-reload` on every boot, on the critical path | real-HW journal + lab trace + git history | **111 ms per qube boot** (real HW); all 18 generators re-run | `patches/0001` (1 line) |
| F4 | PVH qube kernels do ~100 000 I/O-port VM exits "calibrating" the CPU against a PIT that does not exist | real-HW dmesg + lab dmesg + kernel source | **67 ms per qube boot** (real HW); 14.6-336 s per boot in the nested lab | `patches/0002` (1 line, kernel, not built) |
| F5 | qubesd's event loop is blocked while libvirt/libxl builds a domain (`createWithFlags`) | lab probe | 1.0-1.42 s of complete qubesd freeze per qube start; 21.5 s when the netvm's vif backend did not answer (lab only) | design change (upstream #10648 area) |
| F6 | (4.3 only) `qvm-shutdown` of a slow guest freezes qubesd until the guest acknowledges | lab probe | 43.6 s freeze observed (lab, starved guest) | backport core-admin `bc93a9b` (already in 4.4) |
| F7 | LVM pool: full `lvs` after every volume step (3 per start, 5 per shutdown) and ~160 extra dom0 processes per start/stop from the block-export udev script | lab process trace; upstream #7224 | 0.50-0.54 s start / 1.50 s shutdown of serialized LVM work (lab only) | `patches/0003` + pytest (pre 4 failed / post 7 passed) |
| F8 | `Persistent=true` timers catch up at every boot of template-based qubes; they delay `is-system-running`, which decides when a preloaded disposable is ready | lab journal + preload run | `unbound-anchor` 12.0-12.4 s per boot of an offline qube; preload declared ready 13.9 s after qrexec (lab); real HW depends on template age | agent drop-ins (not written) |
| F9 | small: `qubes.WaitForSession` 0.1 s polling; PAM `runuser` per daemon start; `SetMonitorLayout` xrandr polling | source + lab | ≤0.1 s; ~0.1 s (lab) | optional |

---

### F1 — The qrexec fork server is started last in a new session (≈0.5 s on every first GUI app launch)

**Where.** `qubes-gui-agent-linux@2ff799a appvm-scripts/usrbin/qubes-session:56-65` starts
`qubes-graphical-session.target` and then runs `qubes-session-autostart`
(`qubes-core-agent-linux@573c5c0 app-menu/qubes-session-autostart:70-104`), a Python script
that imports pyxdg, GLib/Gio and dbus (`qubesagent/xdg.py:1-8, 83-123`), parses every
`/etc/xdg/autostart/*.desktop` and launches them one by one in directory order. The fork server
is just one of these entries (`appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop`).
Every service with `wait-for-session` (`qubes.StartApp` from the app menu, "open in
disposable", `qvm-run` of GUI apps) first runs `qubes.WaitForSession`
(`qubes-core-qrexec@af10573 qubes-rpc-base/qubes.WaitForSession:10-12`), which loops until
the fork server's socket `/var/run/qubes/qrexec-server.$user.sock` exists.

**Evidence — real hardware (`disp4869`, journal wall clock and socket ctime, same guest clock):**

| event | time | |
|---|---|---|
| `qubes-qrexec-agent.service` ready (`qvm-start` returns about here) | 21:53:27.733 | 0 |
| Xorg socket `/tmp/.X11-unix/X0` | 21:53:28.363 | +0.63 |
| Xorg qubes driver connected ("Ok, somebody connected") | 21:53:29.588 | +1.86 |
| `qubes-graphical-session.target` reached (end of `qubes-session:60`) | 21:53:30.155 | +2.42 |
| fork-server socket created | 21:53:30.654 | **+0.50 after the target** |
| `qubes.StartApp+xfce4-terminal-dom0` executed | 21:53:30.838 | +3.11 |

**Evidence — lab exec trace** (`raw/tstart1.execs.txt`, kernel clock): `qubes-session`
324.284 s → `qubes-session-autostart` 324.405 s → `qrexec-fork-server` **325.873 s**.

**Impact.** About 0.5 s (real HW, ~16 % of the 3.1 s "qrexec ready → app running" phase) on
the first GUI app of every freshly started qube, i.e. on every app opened in a non-preloaded
disposable. Preloaded disposables only benefit when they still wait for the session.

**Minimal fix (qube side only).** `patches/0004-gui-agent-start-qrexec-fork-server-before-autostart.patch`:
start `/usr/bin/qrexec-fork-server &` in `qubes-session` right after
`systemctl --user start qubes-graphical-session.target`, and add `NotShowIn=QUBES;` to its
`.desktop` file so `qubes-session-autostart` (called with `QUBES` in its environment list,
`qubes-session:65`) does not start a second copy (a second copy would unlink and re-bind the
socket, `libqrexec/unix-server.c:37-49`). GuiVM/full-desktop sessions (xfce4-session, which
never matches `QUBES`) keep using the entry. `bash -n` and a desktop-file parse pass; **not
live-tested.** Note: the later bare `wait` in `qubes-session` then waits on the fork server
instead of falling through to `sleep inf` — both keep the script alive, same behaviour.

**Security.** Qube-internal ordering only. dom0, qrexec policy and protocol unchanged;
`qubes.WaitForSession` still waits for the same socket and `systemctl --user
is-system-running`; the fork server runs as the same user with the same exported environment
(minus the `GIO_LAUNCHED_DESKTOP_FILE*` variables Gio adds today, which leak into every app the
fork server starts). No invariant touched.

**Regression risk.** Low-moderate: an app may now start while other autostart entries (keymap,
polkit agent) are still starting — there is no ordering guarantee between autostart entries
today either. Needs a test with Debian/Whonix templates and with `guivm-gui-agent`.

---

### F2 — Every disposable waits for dom0 app-menu generation before it is started

**Where.** `qubes-desktop-linux-common@992d022 qubesappmenusext/__init__.py:112-114`: the
`domain-create-on-disk` handler **awaits** `update_appmenus()`, which runs
`qubes.UpdateAppMenusFor+<vm>` in the GUI domain — for dom0:
`runuser -u user -- qubes-rpc-multiplexer`, i.e. a PAM session, a **login shell** (`sh -l`,
sourcing all of `/etc/profile.d`) and `qvm-appmenus --update --force` (Python, Admin API calls,
`xdg-desktop-menu`). core-admin awaits that event in `QubesVM.create_on_disk()`
(`qubes/vm/qubesvm.py:2514-2541`), which `DispVM.gen_disposable()` awaits before returning
(`qubes/vm/dispvm.py:990-1014`); only then is the disposable started. Independently, cloning
the label from the disposable template (`dispvm.py:392-409` → `property-set:label`,
`qubesappmenusext/__init__.py:158-163`) already scheduled the same update in the background, and for
preloaded disposables `features['internal']=True` (`dispvm.py:1016-1026`) schedules a
removal and `use_preload()` deleting it schedules another update (`qubesappmenusext/__init__.py:225-241`);
`remove_from_disk` (`:151-156`) then runs `RemoveAppMenusFor` (awaited).

**Evidence (lab only, dom0 process trace and qubesd journal).**
* `disp8320` (`qvm-run --dispvm=default-dvm`): "Creating directory" 978.794 → "Starting qube"
  979.755 = **0.96 s**, filled by two concurrent `UpdateAppMenusFor+disp8320` runs (0.89 s and
  0.87 s: `runuser` 0.1 s, `sh -l` profile scripts 0.25 s, `qvm-appmenus` 0.51 s).
* preloaded `disp1980`: "Creating directory" 191.710 → "Starting qube" 192.691 = **0.98 s**,
  with *Updating, Removing, Updating appmenus* all started within 8 ms.
* earlier journal (another reviewer's qubes): removal runs took 0.7-3.2 s each.

**Impact.** On every non-preloaded disposable (menu "open in disposable", `qvm-open-in-dvm`,
`qvm-run --dispvm`) the qube starts ~1 s later in the lab; real-hardware duration not measured
(expected a few hundred ms: PAM session + login shell + one Python Admin API client). Each
disposable lifecycle also costs 3 (normal) to 5 (preloaded) such runs of dom0 CPU, during the
moment the user waits for the disposable. Maintainers suspected app-menu work in the
disposable cycle (ben-grande in #10773); no issue tracking this was found in a quick search.

**Minimal fix.** `patches/0005-desktop-linux-common-do-not-await-appmenus-for-disposables.patch`:
for `auto_cleanup` disposables do not await; reuse the update already pending from the label
clone (or schedule one in the background, tracked in `vm_tasks`). `remove_from_disk` and
`domain-shutdown` already wait for pending tasks (`collect_pending_tasks`, `:122-130`, `:264-270`), so
ordering of create/remove is kept. `py_compile` OK; **not live-tested**. Further optional
savings: call the dom0 service without a login shell, coalesce the per-VM tasks.

**Security.** dom0-side timing change in a cosmetic extension: same `qvm-appmenus` code, same
inputs (the template's menu features are parsed exactly as now), no new parsing, no new
privilege, colours/labels unchanged. Not touching qrexec policy or the disposable's isolation.

**Regression risk.** Low: menu entries of a new disposable can appear up to ~1 s later; the
pre-existing race between the background *remove* (internal) and *update* tasks of preloaded
disposables is unchanged.

---

### F3 — Obsolete `systemctl daemon-reload` on every qube boot (111 ms real HW, critical path)

**Where.** `qubes-core-agent-linux@573c5c0 vm-systemd/mount-dirs.sh:50`
(`under_systemd && systemctl daemon-reload || exit 0`). Added in `91d312ae` (2025-01-26,
custom-persist) because `disable_persistent_home/usrlocal` then wrote runtime drop-ins to
`/run/systemd/system/*.mount.d/`; `0a8274bd` (2025-02-27) replaced those by flag files checked
with `ConditionPathExists=!` (`vm-systemd/home.mount:2`, `usr-local.mount:2`,
`init/functions:290-298`), which systemd evaluates when the unit starts. Since then the reload
does nothing useful, in every qube.

**Evidence.**
* Real hardware (`disp4869`): `Reload requested from client PID 437 ('systemctl') (unit
  qubes-mount-dirs.service)` at 4.679 s, `Reloading finished in 111 ms`;
  `qubes-mount-dirs.service @3.098s +316ms` is on the critical chain of
  `qubes-qrexec-agent.service` (`Before=local-fs.target`, `qubes-mount-dirs.service:9`).
* Lab trace: the 18 system generators run twice, at boot (301.4 s) and at the reload
  (310.7 s); `Reloading finished in 468 ms` (contended lab).

**Impact.** ~0.11 s added to every qube/disposable/preload boot on real hardware.

**Fix.** `patches/0001-core-agent-mount-dirs-drop-unneeded-daemon-reload.patch` (replace the line
by `exit 0`; `bash -n` OK; not boot-tested — the lab was too slow for an A/B during the session).

**Security.** Qube-side only; custom-persist keeps disabling persistent `/home`/`/usr/local`
through the same flag files (created before `home.mount`/`usr-local.mount` start, `Before=` in
`qubes-mount-dirs.service:9`). **Risk:** low.

---

### F4 — PVH qube kernels "calibrate" the CPU against a non-existent PIT (67 ms per boot real HW)

**Where.** Linux `v6.18 arch/x86/kernel/tsc.c:910-922` `native_calibrate_cpu_early()` →
`quick_pit_calibrate()` (`:568-637`). Xen guests override only `x86_platform.calibrate_tsc`
(`arch/x86/xen/time.c:563-571`), not `calibrate_cpu` (KVM, Hyper-V, VMware, ACRN and Jailhouse
override both). In a PVH guest the legacy PIC is still the default at that point (switched to
`null_legacy_pic` only later in `probe_8259A()`, `i8259.c:325-341`), so the PIT loop runs: port
0x42 always reads 0xff, `pit_expect_msb(0xff)` does its full 50 000 iterations × 2 `inb` (each
an I/O VM exit to Xen), then the calibration fails ("tsc: Fast TSC calibration failed") and
`determine_cpu_tsc_frequencies()` (`:1449-1476`) sets `cpu_khz = tsc_khz` from Xen anyway.

**Evidence.**
* Real hardware (`disp4869`, kernel **7.3.4**, so still present in the newest Qubes VM kernel):
  `[0.000004] HVMOP_pagetable_dying not supported` → `[0.067232] tsc: Fast TSC calibration
  failed` — **67 ms**; the only code between the two messages is the end of
  `xen_hvm_guest_init()` and `tsc_early_init()` (`setup.c:1003-1005`, `enlighten_hvm.c:226-228`).
* Lab: 14.6 s, 16.0 s, 23.9 s, **258.5 s** (that boot reported
  `Startup finished in 4min 56.942s (kernel)`) and 336.2 s (preloaded `disp1980`) — the largest
  item of every lab boot, and a likely contributor to the lab's own load while several reviewers
  boot qubes (each nested I/O exit costs the L0 host too).

**Impact.** 67 ms (real HW, this CPU; scales with VM-exit cost) on the critical path of every
PVH qube start — AppVMs, disposables, preloads, templates.

**Fix.** `patches/0002-linux-x86-xen-use-xen_tsc_khz-for-calibrate_cpu.patch`:
`x86_platform.calibrate_cpu = xen_tsc_khz;` in `xen_hvm_init_time_ops()` (HVM/PVH domUs; PV dom0
unaffected). Not built. Related upstream series: S. Christopherson, "x86/tsc: Add dedicated
hypervisor hooks for getting known TSC/CPU frequencies" v5 (xen-devel, 2026-07-01) — in the
posted 11/51 Xen gets `get_tsc_khz` only, so the exit storm would remain.

**Security.** Guest kernel only; resulting `cpu_khz`/`tsc_khz` identical to today; no Xen/dom0
change. **Risk:** very low.

---

### F5 — qubesd is frozen while libvirt builds the domain (lab: 1.0-1.35 s per start)

**Where.** `qubes-core-admin@73933dd qubes/vm/qubesvm.py:1593-1597`
(`_update_libvirt_domain()`, `createWithFlags(VIR_DOMAIN_START_PAUSED)`) and `:1666`
(`resume()`) are synchronous calls inside the asyncio loop; libxl also runs the block hotplug
scripts before returning.

**Evidence (lab only).** The qubesd probe (normal RTT ~1 ms) saw exactly one unresponsive window
per qube start, from the end of the start's last `lvs` to the spawn of `qubesdb-daemon`:
**1.196 s** (`raw/cycle1/start1`), **1.35 s** (`raw/tstart1`), 1.36-1.42 s for each of 4 other
domain builds during `raw/preuse1`; the same 1.0 s gap is in `raw/boot0` (storage done +0.63 s,
hotplug +1.62 s). Worst case: when the netvm's vif backend did not answer (starved
`sys-firewall`), qubesd was unresponsive for **21.5 s** while libxl waited and then failed the
start (`raw/disp1`).

**Impact.** While any qube (incl. a background preload refill or autostart qubes at login) is
being built, every Admin-API client (menu, widgets, Qube Manager, `qvm-*`, policy evaluation that
needs qubesd) waits. Real-HW duration unmeasured. Same class as upstream #10648/#10773.

**Possible fix.** `await asyncio.to_thread(...)` for `createWithFlags`/`resume` while keeping
`startup_lock` (the lifecycle waiters of `68ead88` already decouple state updates). **Not
prototyped**; needs maintainer review of everything that reads a `Transient` domain.
**Security:** no change in validation or qube-facing interfaces. **Risk:** moderate.

---

### F6 — (Qubes 4.3 only) `qvm-shutdown` of a slow guest freezes qubesd

Installed 4.3.53 calls `self.libvirt_domain.shutdown()` synchronously; core-admin main replaced
it by an `xl shutdown -F` subprocess in `bc93a9b` ("Avoid hanging qubesd on unresponsive domU
shutdown", for #10648/#10074), tagged v4.4.0/v4.4.1 only. Lab: qubesd probe RTT **43.6 s**
starting 0.22 s after `qvm-shutdown --wait` to a starved (not hung) guest (`raw/cycle1/shut1`).
**Fix:** backport `bc93a9b` to 4.3. **Security/risk:** as upstream (low).

---

### F7 — LVM pool: a full `lvs` after every volume step, and a udev script storm per LVM write

**Where.** `qubes/storage/lvm.py` (core-admin `73933dd`): `ThinVolume.start()` refreshes the
whole cache in `finally` (`:804-820`, `:818`), `stop()` likewise (`:822-836`), `_commit()` after
each rename (`:512`, `:516`); `reset_cache_coro()` (`:1002-1004`) = one full `lvs` of all LVs;
every removal is preceded by `blkdiscard -p 1G` (`:968-985`). In dom0 each LVM metadata write
closes the PV, udev's inotify watch turns it into a `change` uevent, and
`udev-qubes-block.rules:28-29` re-runs `udev-block-add-change`
(`qubes-linux-utils@caf6beb udev/udev-block-add-change`, `refresh_another` `:58-64`, `:84-98`) for
the PV, its partition and its disk, which all conclude "in use".

**Evidence (lab, light-load runs; counts are load-independent).**

| operation | run by qubesd | serialized storage window (lab) | udev-spawned dom0 processes |
|---|---|---|---|
| AppVM start | 3 `lvcreate`, 3 `lvs` | 0.50-0.54 s | 156-164 (49-52 script runs) |
| AppVM shutdown | 2 `lvrename`, 2 `lvremove`, 2 `blkdiscard`, 5 `lvs` (+1 `lvremove`/`blkdiscard` once revisions exceed `revisions_to_keep`) | 1.50 s (`qvm-shutdown --wait` waits for it) | 167 (43 script runs) |
| disposable create+failed start+cleanup (`disp1`) | 3 `lvcreate`, 3 `lvremove`, 3 `blkdiscard`, 6 `lvs` | — | 361 |

Upstream: open issue **#7224** "qubesd should batch calls to LVM2" (maintainer: refresh lazily,
"could reduce the number of lvs calls to one on VM startup/shutdown").

**Prototype.** `patches/0003-core-admin-lvm-share-concurrent-cache-refreshes.patch`: a caller
of `reset_cache_coro()` reuses an `lvs` run that *started after* its own LVM change completed
(sequence counters + lock, failed refreshes never reused). Logic test with a simulated `lvs`
(`patches/work/test_lvm_cache.py`, pytest, `QUBES_TREE=` pre/post trees): **pre-fix (main) 4 failed
/ 3 passed, post-fix 7 passed** (`patches/test-lvm-cache-{pre,post}.txt`); the measured start
pattern (volumes finishing 0.18/0.32/0.49 s apart) drops from 3 to 2 `lvs`, and an older `lvs`
result can no longer overwrite a newer one. Not run in a live qubesd.

**Security.** Same snapshots, commits, revision pruning and `blkdiscard` before every removal;
only redundant metadata reads are shared. Do **not** simply skip udev `change` events — they keep
in-use dom0 devices out of the qvm-block export list; any change there needs a maintainer-reviewed
rule. **Risk:** low (coalescing patch).

---

### F8 — `Persistent=true` timers catch up at every boot of template-based qubes

Fedora `unbound-anchor.timer` (daily), `raid-check.timer` (weekly), `logrotate.timer`,
`fstrim.timer` keep stamps in `/var/lib/systemd/timers/` on the root volume, reset to the
template's state at every boot of a template-based qube; if the template last ran >1 day ago,
every AppVM/disposable boot runs the missed jobs, and their results are discarded at shutdown.
`qubes.WaitForRunningSystem` (`qubes-core-agent-linux qubes-rpc/qubes.WaitForRunningSystem:4`,
`systemctl --wait is-system-running`) — what core-admin waits for before declaring a preloaded
disposable ready (`qubes/vm/dispvm.py:666-739`; in the lab only this one, because the template
lacks `supported-feature.late-gui-daemon`) — waits for those jobs.
**Evidence (lab):** stamps from 2026-12-03; in the offline `pb-start-1` `unbound-anchor.service`
ran **12.0-12.4 s** at boot (DNS timeouts) and `raid-check` ran; `userspace 20.7 s` vs
`multi-user.target reached after 10.4 s`. In the preloaded disposable `disp1980` the same two jobs
started at boot and `qubes.WaitForRunningSystem` returned **13.9 s** after qrexec was up and ~11 s
after `multi-user.target` (dom0-clock console timestamps), i.e. the preload was declared ready
~11 s later than its services were (consistent with, not proven to be, the unbound-anchor wait). On the real-HW disposable the stamps were fresh and
nothing fired at boot (frequency depends on template age). Qubes already disables
`dnf-makecache.timer`/`apt-daily*` (`vm-systemd/75-qubes-vm.preset:68,86-87`).
**Fix:** for non-fully-persistent qubes add drop-ins `ConditionPathExists=/run/qubes/persistent-full`
to these catch-up services (or `Persistent=false` to their timers). **Security:** qube-internal;
templates still run them; update checks untouched. **Risk:** low.

---

### F9 — Small items

* `qubes.WaitForSession` polls `test -e socket; sleep 0.1` (`qubes.WaitForSession:10-12`):
  ≤100 ms (avg ~50 ms) extra latency, ~10 forks/s while waiting.
* `start_daemon()` (`qubesvm.py:2411-2435`) uses `runuser -u user --` (PAM session + audit
  records) for `qubesdb-daemon` (0.11-0.14 s in the lab, between domain build and `resume()`)
  and `qrexec-daemon`; dropping privileges with `create_subprocess_exec(user=, group=,
  extra_groups=)` would avoid PAM but changes limits/session handling — maintainers' call.
* `qvm-start-daemon` calls `qubes.SetMonitorLayout` right after start; the qube side
  (`qubes-set-monitor-layout:13`) polls `xrandr -q` every 0.1 s until Xorg is up (held the qrexec
  session 1.66 s on real HW). Harmless.
* For the audio reviewer: on real HW `pipewire`/`wireplumber` (incl. libcamera probing) start
  with the user manager and compete with Xorg start-up (on F1's critical path) for 2 vCPUs.
* Robustness note (not performance): deleting `preload-dispvm-max` while a refill was booting
  killed it as intended, but qubesd logged a misleading "Cannot connect to qrexec agent for 600
  seconds" after 116 s and a "Task exception was never retrieved" traceback from
  `on_domain_preload_dispvm_used` (`raw/preuse1.journal`).

## Live measurements

### Throwaway AppVM `pb-start-1` (fedora-44-xfce, 400/1500 MB, no netvm)

| run | lab load | `qvm-start` / `qvm-shutdown --wait` | storage step | qubesd frozen | guest PIT loop | result |
|---|---|---|---|---|---|---|
| boot0 (first boot, initialises private) | light | **30.57 s** | 0.54 s | ~1.0 s (trace gap) | 14.6 s | ok |
| start, cycle 1 try 1 | heavy | 124.4 s | — | — | 23.9 s | **failed**: qrexec 120 s timeout |
| start1, cycle 1 try 2 | moderate | **37.50 s** | 0.50 s | 1.20 s (probe) | 16.0 s | ok; later qrexec calls hit `vchan connection timeout` |
| tstart1 (traced, stock kernelopts, qrexec_timeout 600) | very heavy (host steal 52 %) | **327.0 s** | ~6 s (overlapping other qubes' LVM) | 1.35 s | **258.5 s** | ok |
| shut0 | light | **8.57 s** (guest ~6.9 s + LVM 1.50 s) | 1.50 s | — | — | ok |
| shut1 | heavy | 103.7 s | — | **43.6 s** (F6) | — | **failed** (guest too slow) |
| tshut1 | very heavy | 57.6 s | — | — | — | **failed** (guest too slow; killed) |

Light-load start (boot0), seconds after `qvm-start`: qubesd "Starting qube" +0.09 → LVM
+0.10…+0.63 → domain build with qubesd frozen +0.63…+1.65 (block hotplug +1.62) → `qubesdb-daemon`
via `runuser` +1.68…+1.80 → resume +1.81 → qrexec wait +1.85…+30.51 (guest: PIT loop 14.6 s,
kernel 17.7 s, userspace to qrexec ~11 s) → `qubes-guid`/pacat by `qvm-start-daemon` +30.61.
Light-load shutdown (shut0): guest shutdown 6.9 s, then 1.50 s of LVM (blkdiscard + lvremove of
root-snap/volatile, 2 renames for private, 5 `lvs`) before `qvm-shutdown --wait` returns.

Inside the traced boot (`raw/tstart1.execs.txt`): 347 execs until `qrexec-agent`, 636 until the
fork server; **`qubesdb-read`/`multiread`: 13 before `qrexec-agent`, 24 until the session is
ready** (negligible); 31 `modprobe`, 23 `mount`, 8 `cdrom_id`; 18 generators run twice (F3).

Real hardware reference (`disp4869`): `Startup finished in 1.391s (kernel) + 5.191s (userspace)`,
qrexec ready at 6.56 s, session ready +2.9 s, first app +3.1 s; critical chain
`qrexec-agent ← systemd-user-sessions ← network.target ← qubes-network-uplink (+258 ms) ←
basic.target ← dbus-broker (+913 ms) ← … ← qubes-mount-dirs (+316 ms) ← dev-xvdb`.

### Disposables

| run | what happened (lab) |
|---|---|
| `qvm-run --dispvm=default-dvm --no-gui true` (`raw/disp1`) | **failed after 24.6 s**: "Creating directory" → "Starting qube" took 0.96 s (two `UpdateAppMenusFor`, F2); 3 `lvcreate` + `lvs`; then `libxenlight failed to create new domain` because the vif backend in the starved `sys-firewall` timed out (`libxl_device.c:1224 ... rc -9`); qubesd was **unresponsive for 21.5 s** during that `createWithFlags` (F5); cleanup 3 `lvremove` + 3 `blkdiscard` + `lvs`. The second requested run was not attempted: `sys-firewall` stayed starved and it would only have failed the same way while adding load to the shared lab. |
| preload, own DVM template `pb-start-2` (offline, `qrexec_timeout` 600), `preload-dispvm-max=1` | preloaded `disp1980`: appmenus x3 and 0.98 s before "Starting qube" (F2); boot 367 s, of it **336 s PIT loop** (F4); `qubes.WaitForRunningSystem` **13.9 s** after qrexec was up while `unbound-anchor`/`raid-check` catch-up jobs ran (started 01:15:58, `multi-user.target` 01:16:03, "running" 01:16:14, dom0 clock; F8); `set_mem` to pref mem "Failed to set memory" after 3.0 s (cf. #11121); paused 385 s after the feature was set. |
| `qvm-run --dispvm=pb-start-2 --no-gui -p ...` using that preload (`raw/preuse1`) | dom0 side: client start → "Requesting preloaded qube" 0.10 s → "Using preloaded qube" **+13 ms** (unpause + mark used); a background `UpdateAppMenusFor` and, 3 s later, the refill (another full create/boot) started. The command itself then hung: the unpaused guest was CPU-starved (`rcu_preempt kthread starved for 17710 jiffies` on its console), so no end-to-end number; interrupted after 401 s and the disposable was cleaned up (removed, not reused). |

So in this lab the dom0 part of a preloaded request is ~0.1 s versus ~1 s of dom0 work before a
non-preloaded disposable even starts booting (F2+F5), and the boot itself is minutes. Freshness
is preserved: the preloaded qube is removed from the list when requested and is never handed out
twice; the refill is a new qube.

## Checked, no problem found

* `qrexec-daemon` start-up wait (`qubes-core-qrexec daemon/qrexec-daemon.c:313-358`):
  event-driven (`poll` on a pipe, the 1 s timeout only prints dots); vchan connect via
  `qubes_wait_for_vchan_connection_with_timeout`. `qvm-run` adds no extra sleeps.
* `qrexec-agent` init (`agent/qrexec-agent.c:407-430`): blocks on `libvchan_wait`, then
  `READY=1`.
* `qmemman` request during start runs in a thread (`qubesvm.py:1573`); no ballooning was needed.
* `Storage.verify()` uses the cached LVM data (no LVM call); `ThinVolume.remove()` of a
  disposable's snapshot volumes does not run an extra `lvs` (early return, `lvm.py:562-563`).
* `qubes-sysinit.sh:16-18` xenbus wait loop never iterates; `qubes-gui-agent-pre.sh` uses
  `qubesdb-read -w`; gui-agent `XOpenDisplay` retry only on `EAGAIN`; no `udevadm settle` in the
  boot path (only the `resize-rootfs` RPC).
* `qubesdb-read` process count during boot: 13 before qrexec, 24 in total.
* `_domain_stopped_coro` 0.25 s poll (`qubesvm.py:1863-1864`) does not iterate in practice.
* Preload refill delay (`preload-dispvm-delay`, default 3 s, `dvmtemplate.py:619-628`) is
  intentional; the disposable used from a preload is a different, unused qube (freshness kept).
* Guest shutdown path: no fixed sleeps; lab shutdown time came from console logging and CPU
  starvation.

## Not verified

* Real-HW cost of F2, F5, F7 (needs a real dom0). F1-F4 fixes are not boot-tested (lab too slow
  during the session; no kernel build space). F8 real-HW frequency depends on template age.
