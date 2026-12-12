# QubesOS/qubes-core-admin-client#540 on bare metal, built as RPMs (qvm-template: no gzip round trip)

Run on 2026-12-12 on a bare-metal Qubes OS 4.3.2 machine (Intel Xeon E-2386G, 6 dom0 vCPUs, Xen 4.19.6, dom0 kernel
6.18.64-1.qubes.fc41, rpm 4.20.1, tar 1.35, zlib-ng-compat 2.2.3, Python 3.13.9). KSM was off in dom0 for every run
(`/sys/kernel/mm/ksm/run` = 0, `pages_shared` = 0 at the start and end of each log), and Xen does no page sharing
between qubes. Other throwaway qubes of other test lanes were running (9 to 23 domains); load is recorded per run.

Template RPM: `qubes-template-debian-13-xfce-4.3.0-202609140233.noarch.rpm` from yum.qubes-os.org (1592163907 bytes,
sha256 `39da8f83...`, `rpm -K`: digests signatures OK), the same file as in the PR body's measurement.

## What was built

`python3-qubesadmin` and `qubes-core-admin-client` RPMs from the package's own `rpm_spec/qubes-core-admin-client.spec.in`
with `rpmbuild -bb -D "dist .fc41"` in a Fedora 41 container, from `git archive` of the exact commit:

| arm | commit | `tools/qvm_template.py` | `tools/qvm_template_postprocess.py` |
|---|---|---|---|
| before | main `9bd168a0688e` (the PR's base) | `d0c26554...` | `a5b94433...` |
| after | PR head `acd747bd6d81` | `087d4a60...` | `92d13490...` |

Main's `python3-qubesadmin` 4.4.3 declares `Conflicts: qubes-core-dom0 < 4.4.1`, so both arms ran with a
`qubes-core-dom0` RPM built from core-admin main `e27c86b6` (4.4.1) installed as well. `--nodeps` only skipped
`qubes-core-admin-client`'s `Requires: qubes-core-qrexec >= 4.4.2` (dom0 has qubes-core-qrexec-dom0 4.3.15). Afterwards
the signed 4.3.53 / 4.3.36 packages were reinstalled: `rpm -V` clean (only the `/var/run/qubes` mode note that the
machine had before), `rpm -U --test` of the stock packages without `--nodeps` reports no dependency problem, no
suspended device-mapper devices.

## End to end: a real `qvm-template install`

A PATH shim (`/usr/bin/time` around `rpm2archive` and `tar`) logged every call with its CPU time. One install per arm,
run as root in dom0, template name `e2e-px2-d13x`, removed after each arm.

`logs/e2e-540.log`, without `--skip-start` (the template is started for qubes.PostInstall), then started again with
`qvm-run`:

| | main `9bd168a0` | PR `acd747bd` |
|---|---|---|
| calls | `rpm2archive -` / `tar xz ...` and `rpm2archive -` / `tar xzSOf - ...` | `rpm2archive -n -` / `tar x ...` and `rpm2archive -n -` / `tar xSOf - ...` |
| `qvm-template install` exit, wall time | 0, 246.3 s | 0, 112.7 s |
| CPU of all rpm2archive and tar processes | 322.0 s | 98.3 s |
| CPU of `qvm-template` and all its children | 402.7 s | 180.2 s |
| template after install | TemplateVM, `qrexec` feature 1 | TemplateVM, `qrexec` feature 1 |
| `qvm-run -p e2e-px2-d13x ...` (start + run) | rc 0, `debian 13.7`, 13.8 s | rc 0, `debian 13.7`, 13.9 s |

The root volume differs between the two arms in this run because qubes.PostInstall boots the template and writes to it,
so the byte comparison was done in a second run with `--skip-start` (`logs/e2e-540b.log`):

| | main `9bd168a0` | PR `acd747bd` |
|---|---|---|
| `qvm-template install --skip-start` exit, wall time | 0, 241.0 s | 0, 111.1 s |
| CPU of all rpm2archive and tar processes | 330.6 s | 105.7 s |
| root volume sha256 (20 GiB) | `eca46ee9...` | `eca46ee9...` |

In this second run (and, by the same code path, probably the first) `qvm-template` also printed
`Failed to set default application list ... PermissionError` in both arms: run as root, it extracts to a temporary
directory that the `user` account running `qvm-appmenus` can't read. That comes from running the tool as root, not from
this change.

Every install also logs `tar tvf .../root.img.part.00` exiting with 2 in both arms: `get_root_img_size()` reads the
size from the first header of a split tar part and ignores the exit code. Unchanged by this PR.

## CPU time of the two pipelines, 5 runs per arm (`logs/bench-540.jsonl`, summary `logs/bench-540-summary.txt`)

`bin/worker.py` imports `qubesadmin` from each RPM's payload (`rpm2cpio`, same file hashes as above) and runs the real
`extract_rpm()` or `import_root_img()` in a fresh `python3`, interleaved (odd repetitions stock first, even ones patched
first). The fake root volume sha256-hashes the stream instead of writing it to a pool, as in the PR body. CPU = user + sys
of the child processes (rpm2archive, tar). Median (min-max):

| pipeline | main: CPU s | PR: CPU s | main: wall s | PR: wall s | output |
|---|---|---|---|---|---|
| `extract_rpm()` | 135.4 (125.2-137.0) | 10.8 (9.6-11.1) | 103.0 (87.0-104.7) | 10.5 (7.9-11.5) | same tree in all 10 runs |
| `import_root_img()` | 217.9 (201.1-221.1) | 94.5 (91.0-98.0) | 174.0 (143.6-178.0) | 94.1 (87.1-106.7) | root.img `eca46ee9...` in all 10 runs |

In `import_root_img()` the patched pipeline still spends about 75 s in the inner `tar xSOf -` (31 s user, 44 s sys)
that unpacks root.img from the part stream; that work is the same in both arms, and its sys time is higher in this
dom0 than in the PR body's measurement outside Qubes.

## Files

- `logs/e2e-540.log`, `logs/e2e-540b.log`: the two end-to-end runs (package swaps, file hashes, shim output, restore).
- `logs/bench-540-env.txt`, `logs/bench-540.jsonl`, `logs/bench-540-summary.txt`: the pipeline benchmark.
- `scripts/e2e-540.sh`, `scripts/e2e-540b.sh`, `scripts/bench-540.sh`, `scripts/lib.sh`, `bin/worker.py`: what ran.
- `build/`: `build.sh`, and per arm the `SOURCE_COMMIT`, `SHA256SUMS` and full `rpmbuild` log (also the core-dom0
  RPM of main `e27c86b6` used in both arms).
