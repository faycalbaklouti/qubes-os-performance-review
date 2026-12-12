# QubesOS/qubes-desktop-linux-common#83 on bare metal, built as RPMs (appmenus: skip updates for auto-cleanup disposables)

Run on 2026-12-12 13:30-13:36 UTC on a bare-metal Qubes OS 4.3.2 machine (Intel Xeon E-2386G, 6 dom0 vCPUs, Xen
4.19.6, dom0 kernel 6.18.64-1.qubes.fc41, stock qubes-core-dom0 4.3.53, dom0 is the GUI qube). KSM was off in dom0
(`/sys/kernel/mm/ksm/run` = 0, `pages_shared` = 0 at start and end), and Xen does no page sharing between qubes.
11 domains were running.

## What was built

`qubes-desktop-linux-common` and `qubes-menus` RPMs from the package's own `rpm_spec/desktop-linux-common.spec.in`
with `rpmbuild -bb -D "dist .fc41"` in a Fedora 41 container, from `git archive` of the exact commit:

| arm | commit | installed `qubesappmenusext/__init__.py` |
|---|---|---|
| before | main `992d022cd39b` (the PR's base) | `563ecfdd...` |
| after | PR head `9428ee944545` | `82c875eb...` |

Each arm installed both RPMs over the signed 4.3.1 packages and restarted qubesd, so it loads the extension. After the
run the signed 4.3.1 packages were reinstalled: `rpm -V qubes-desktop-linux-common qubes-menus` clean.

## What ran (`logs/e2e-83.log`)

Disposable template `e2e-px2-dvm` (fedora-44-xfce AppVM, `template_for_dispvms=True`, `appmenus-dispvm=1`,
`menu-items` copied from `default-dvm`: `qubes-run-terminal.desktop thunar.desktop org.mozilla.firefox.desktop
xfce-settings-manager.desktop`). Per arm: one warm-up disposable, then 8 timed `qvm-run -p --dispvm=e2e-px2-dvm --
hostname` (start, run, shutdown), counting the qubesd lines `Updating appmenus for '<disposable>'` and
`Removing appmenus for '<disposable>'`; then a named disposable (`qvm-create --class DispVM`, start, stop, remove).

| | main `992d022c` | PR `9428ee94` |
|---|---|---|
| unnamed disposable: appmenus calls, each of 8 runs | 2 updates + 1 removal | 0 updates + 1 removal |
| `qvm-run --dispvm` start + run + shutdown, median (min-max) of 8 | 9.41 s (9.28-10.37) | 9.16 s (8.86-11.34) |
| named disposable (regression) | 2 updates + 1 removal | 2 updates + 1 removal |

The time saved per disposable is about 0.25 s of a 9.4 s start-run-stop cycle here, where dom0 is the GUI qube and
`qvm-appmenus` runs locally. It was not measured with a separate GUI qube (sys-gui), where each update is a qrexec
call into that qube.

With main installed, the named disposable's two updates ran at the same time and one of them failed with
`FileExistsError: [Errno 17] File exists: '/home/user/.local/share/qubes-appmenus/e2e-px2-nd83/apps'` in
`qvm-appmenus` (logged twice: by the service and by qubesd). The named disposable started anyway, and the same step
with the PR installed logged no error. The PR does not change named disposables, so this looks like a race that
already exists on main; it was seen once and not investigated further.

An earlier run of the same scenario on this machine (other lane, 11:33 UTC, RPMs of the same two commits, preloaded
disposables included) is in the security-lab tracker: `proofs/QubesOS__qubes-desktop-linux-common__83/`.

## Files

- `logs/e2e-83.log`: the run, including package swap, file hashes, per-disposable counts and the restore.
- `scripts/e2e-83.sh`, `scripts/lib.sh`: what ran (`lib.sh` got the `boot_id` line and the swap-log line after this
  run; the functions it used are unchanged).
- `build/`: `build.sh`, and per arm the `SOURCE_COMMIT`, `SHA256SUMS` and full `rpmbuild` log.
