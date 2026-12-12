# QubesOS/qubes-core-admin#1007 on bare metal, built as RPMs (tarwriter: check a whole zero buffer at once)

Run on 2026-12-12 on a bare-metal Qubes OS 4.3.2 machine (Intel Xeon E-2386G, 6 dom0 vCPUs, Xen 4.19.6, dom0 kernel
6.18.64-1.qubes.fc41, Python 3.13.9). KSM was off in dom0 for every run (`/sys/kernel/mm/ksm/run` = 0,
`pages_shared` = 0, checked at the start and end of each log), and Xen does no page sharing between qubes. Other
throwaway qubes of other test lanes were running on the same machine (10 to 23 domains); the 1-minute load average is
recorded per run.

## What was built

`qubes-core-dom0` RPMs from the package's own `rpm_spec/core-dom0.spec.in` with `rpmbuild -bb -D "dist .fc41"` in a
Fedora 41 container, from `git archive` of the exact commit (`build/build.sh`):

| arm | commit | RPM | sha256 of the RPM | installed `qubes/tarwriter.py` |
|---|---|---|---|---|
| before | main `e27c86b604ad` (the PR's base) | `qubes-core-dom0-4.4.1-1.px2base1007.fc41.noarch.rpm` | `f85c523d...` | `404d7f77...` |
| after | PR head `5ba01b24ab92` | `qubes-core-dom0-4.4.1-1.px2pr1007.fc41.noarch.rpm` | `ffcc621b...` | `6d653d80...` |

Both were installed in turn over the machine's signed `qubes-core-dom0-4.3.53-1.fc41` (`rpm -Uvh --oldpackage`),
qubesd was restarted, and afterwards the signed 4.3.53 package was reinstalled: `rpm -V qubes-core-dom0` clean (only
the `/var/run/qubes` mode note that the machine had before), no suspended device-mapper devices.

## End to end (`logs/e2e-1007.log`)

A throwaway qube `e2e-px2-a` (fedora-44-xfce AppVM, 2 GiB private volume with 341 MiB of files) was halted for the
whole run. With each installed package:

| check | main `e27c86b6` | PR `5ba01b24` |
|---|---|---|
| `python3 -m qubes.tarwriter` stream of the private volume (PID fixed to 4242), twice | `5fb7a542...`, 347763712 bytes, both runs | `5fb7a542...`, 347763712 bytes, both runs |
| `qvm-backup` of the qube (encrypted, default compression) | rc 0, 15.0 s, 256245760 bytes | rc 0, 15.4 s, 256245760 bytes |
| `qvm-backup-restore --verify-only` | rc 0 | rc 0 |

The stream holds the GNU sparse member name with the PID; with the PID fixed, the stock and the patched module wrote
byte-identical tar streams. The backup times are single runs on a shared machine, not a speed claim. A full restore
was also attempted, but the script passed `-y`, which `qvm-backup-restore` does not take (rc 2), so no full restore
ran; `--verify-only` is the check the PR states.

## CPU time of the sparse-map scan (`logs/bench-1007.jsonl`, summary `logs/bench-1007-summary.txt`)

`bin/bench_scan.py` loads the `tarwriter.py` taken from each RPM (`rpm2cpio`, same sha256 as installed above) and
times `list(get_sparse_map(f))` in a fresh `python3` per run, in dom0, interleaved (odd rounds stock first, even rounds
patched first), after one warm-up run each. CPU = user + sys of that process. Median (min-max):

| input | runs per arm | main: CPU s | PR: CPU s | main: wall s | PR: wall s | sparse map |
|---|---|---|---|---|---|---|
| fedora-44-xfce root volume (20 GiB LV, 6.08 GB data) | 7 | 7.97 (7.65-8.47) | 4.48 (4.22-4.75) | 11.15 (10.53-12.44) | 7.43 (5.85-8.69) | identical |
| empty 20 GiB volume (private LV of a never-started qube) | 7 | 7.45 (7.31-8.11) | 2.30 (2.09-2.45) | 8.22 (7.90-8.89) | 2.85 (2.41-3.20) | identical |
| 2 GiB random data (file in dom0 `/var/tmp`) | 7 | 0.86 (0.81-1.00) | 0.89 (0.84-0.96) | 1.23 (1.08-1.35) | 1.25 (1.21-1.34) | identical |
| worst case, every 400 KiB buffer zero but its last block (1 GiB file) | 21 | 0.516 (0.435-0.569) | 0.526 (0.460-0.592) | 0.593 (0.457-0.667) | 0.614 (0.500-0.701) | identical |

Blocks compared one by one in the per-block loop (count mode, one run each): root volume 41,943,040 -> 13,579,040;
empty volume 41,943,040 -> 640; random and worst case unchanged.

The root volume is the machine's installed fedora-44-xfce template (4.3.0-202609140233, since updated), not the
pristine image from the RPM used in the PR body, so it holds 6.08 GB of data instead of 5.0 GB.

## Files

- `logs/e2e-1007.log`: the end-to-end run (install, stream hashes, backup, verify, restore of the stock package).
- `logs/bench-1007-env.txt`, `logs/bench-1007.jsonl`, `logs/bench-1007-summary.txt`: the scan benchmark.
- `scripts/e2e-1007.sh`, `scripts/bench-1007.sh`, `scripts/lib.sh`, `bin/bench_scan.py`: what ran.
- `build/`: `build.sh`, and per arm the `SOURCE_COMMIT`, `SHA256SUMS` and full `rpmbuild` log.
