# Restore proof: forkserver lane, 2026-12-10

The bare-metal Qubes OS 4.3.2 host is back to stock as of 17:27:58 UTC, and this lane no longer holds it.
Every row below compares the read-only check run before the lane (16:57-16:58 UTC) with the one run after the
restore (17:27-17:28 UTC). The files are under `forkserver/` on the AWS host.

## What the lane changed in dom0, and how it was put back

1. Qubes `p2f-tpl-a/-b` (clones of fedora-44-xfce), `p2f-app-a/-b`, `p2f-dvm-a/-b` (`preload-dispvm-max=1`) and
   `p2f-cold-a/-b`, all tagged `perf2fork`, plus the disposables made from them. Removed by `kit/90-restore.sh`.
2. `/root/perf2fork` (kit payload, setup logs, results). Copied to AWS, then deleted by `kit/90-restore.sh --purge`.
3. dom0 screen saver. Found active since 16:48 (blank, not locked), `xset s 600 300`, DPMS enabled 600/0/900,
   monitor off. Changed with `xset dpms force on`, `xset s reset`, `xset s off`, `xset -dpms`,
   `xfce4-screensaver-command --deactivate`, and a `--poke` loop every 30 s (`/tmp/perf2fork-ss`). Put back with
   `xset s 600 300`, `xset +dpms`, `xset dpms 600 0 900`, `--activate` and `xset dpms force off`; the loop was
   stopped and `/tmp/perf2fork-ss` removed.
4. Temporary copies of lane scripts (`/root/perf2fork-lane-script.*`), each removed right after it ran.
5. The final freshness check (`dnf5 --refresh check-upgrade`) refreshed dom0's dnf metadata cache. Nothing was installed.

Nothing was installed, swapped or edited in dom0 packages or in fedora-44-xfce, and fedora-44-xfce was never started.

## Evidence

| Check | Before the lane | After the restore |
|---|---|---|
| `qvm-ls --running` | dom0 only | dom0 only |
| `qvm-ls` | default-dvm, dom0, fedora-44-xfce | the same three |
| Qubes named `p2f-*` or `disp<N>` | none | 0 |
| LV names in `qubes_dom0` | 11 names (root, root-pool, swap, vm-default-dvm-private, fedora-44-xfce root and private with two `-back` revisions each, vm-pool) | the same 11 names; 0 `p2f` LVs |
| `/root/perf2fork`, `/tmp/perf2fork-ss` | absent | absent |
| `rpm -V` of qubes-core-dom0, core-admin-client, python3-qubesadmin, gui-daemon, gui-dom0, qrexec-dom0, xfwm4, xfce4-screensaver | only `.M....... /var/run/qubes` | only `.M....... /var/run/qubes` |
| Features | dom0: none; default-dvm: menu-items, appmenus-dispvm 1, empty preload-dispvm | the same |
| fedora-44-xfce prefs, features, root volume info | kit preflight snapshot, 16:59 | identical: 47, 90 and 14 lines, same two revisions |
| fedora-44-xfce started during the lane | - | 0 qubesd "Starting/Activating" lines since 16:57 |
| Services qubesd, qmemman, qrexec-policy-daemon, xenstored, xenconsoled, virtxend, qubes-db-dom0, lightdm | all active | all active |
| qmemmand | pid 42174 | pid 42174 |
| dom0 desktop | Xorg 1973, xfce4-session 2040, qvm-start-daemon 2220 | the same pids |
| Versions | Xen 4.19.6-7, qubes-core-dom0 4.3.53, gui-daemon 4.3.20, qrexec-dom0 4.3.15, kernel 6.18.64-1 | the same; `check-upgrade` with current + security-testing rc 0 (nothing newer) |
| Screen saver | active, not locked, s 600/300, DPMS enabled 600/0/900, monitor off, pids 2214/2222/2232, root grab 1 colour | active, not locked, the same xset and DPMS values, monitor off, the same pids, root grab 1 colour, no poke loop |
| Kit restore | - | `RESTORE: OK (all p2f-* qubes removed, fedora-44-xfce unchanged)` |

One leftover predates this lane and was left as found: the empty `preload-dispvm` feature on default-dvm.

## Files

| File | What it is |
|---|---|
| `bm-run/raw/165714-01-host-state.txt` | Host state before the lane |
| `bm-run/raw/165804-02-ss-state-before.txt` | Screen saver before the lane |
| `bm-run/raw/165819-03-ss-off.txt`, `165827-04-ss-state-on.txt` | Screen saver turned off; root grab 27 colours |
| `bm-run/raw/172651-13-ss-state-end-of-run.txt` | Screen saver still off after the last run; root grab 27 colours |
| `bm-run/raw/14-kit-restore.console.txt`, `results/restore-20261210T172655Z.txt` | `kit/90-restore.sh --purge` output |
| `bm-run/raw/172743-15-ss-restore.txt` | Screen saver put back; poke-loop log (inactive at every 5-minute check) |
| `bm-run/raw/172749-16-ss-state-after.txt` | Screen saver after the restore |
| `bm-run/raw/172753-17-restore-proof.txt` | The full stock receipt after the restore |
| `bm-run/raw/18-template-vs-preflight.txt` | fedora-44-xfce compared with `results/src-template-*.before` |

Each `bm-run/raw/*.txt` starts with the sha256 of the script that produced it, and the script sits beside it as `*.sh`.
