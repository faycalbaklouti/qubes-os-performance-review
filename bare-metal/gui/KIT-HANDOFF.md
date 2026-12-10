# Handoff: bare-metal A/B kit for "dummyqbs: grant-share only window backing pixmaps"

The kit is ready to run the day a bare-metal Qubes OS R4.3.2 host is up. It has not run on Qubes:
no such host exists yet. Everything that works without Xen was built and dry-run on the AWS host.

Location: this directory. Read `TEST-PLAN.md` for the method,
the pass/fail rules, and what a result can and cannot claim.

## Run it on the host

You need:

- The host: Qubes OS R4.3.2 on bare metal, dom0 X on the BMC VGA, lightdm autologin of `user`,
  reachable as `ssh root@HOST` with a key.
- dom0 updated to current + security-testing:
  `qubes-dom0-update --enablerepo=qubes-dom0-security-testing`
- Template `fedora-44-xfce` updated to current + current-testing + security-testing, in the template:
  `sudo dnf upgrade --refresh --enablerepo=qubes-vm-r4.3-current-testing --enablerepo=qubes-vm-r4.3-security-testing`
  (check the repository names with `dnf repolist all`), then shut the template down.
- In dom0, for the pixel checks and screenshots: `python3-xlib`; for the resize step: `xdotool`.
  `preflight` reports both. If missing: `qubes-dom0-update python3-xlib xdotool`.
- In the template, for the `gtkimg` load and the tray icon: Python GTK3 (`python3-gobject`,
  `python3-cairo`, `gobject-introspection`). `push` prints a `GTK3-PYTHON missing` line if they are
  absent. Then install them in the template (`sudo dnf install python3-gobject python3-cairo
  gobject-introspection`), shut the template down and run `create push` again.
- A control machine with `bash`, `ssh`, `tar` and `python3` that can reach dom0. The AWS host works.

Then, from the kit directory:

```bash
cd ./kit
H=root@HOST                       # the dom0 ssh target
./bm-gui.sh -d $H preflight       # read-only: versions, dom0 X driver, session, tools
./bm-gui.sh -d $H create push     # throwaway qube perf2bm-gui-1, scripts, drivers, version check
./bm-gui.sh -d $H wincheck        # every window kind with both drivers, dom0 pixels + PNGs (~5 min)
./bm-gui.sh -d $H ab-private      # lab-method A/B, 4 loads x 3 ABAB pairs (~35 min)
./bm-gui.sh -d $H ab-e2e          # real-session A/B shown in dom0, same schedule (~40 min)
./bm-gui.sh -d $H restore collect analyze
./bm-gui.sh -d $H destroy         # only after the results are copied
```

`./bm-gui.sh -d $H all` runs everything except `destroy` in that order. Results go to
`results/root_HOST/` (`RESULTS.md`, `results.json`, raw logs, screenshots under `dom0/wincheck/`).
If the ssh session of an A/B run drops, the run continues in dom0; re-attach with
`./bm-gui.sh -d $H follow e2e` (or `private`).

If the qube's qubes-gui-agent is not 4.3.21-1.fc44, `push` stops. Rebuild the drivers for that version
on any Linux host with podman, python3 and zstd, then copy `kit/drivers/VERSION` along. This was run
for 4.3.19-1.fc44 as a test (`build/out/4.3.19-1.fc44/`; the patch applies there too):

```bash
./build/build.sh 4.3.22-1.fc44
```

Safety: every command that changes a qube checks the qube feature `perf2bm-throwaway=1`, which only
`create` sets. The driver swap is a bind mount inside that qube; shutting the qube down also undoes it.
dom0 gets only scratch files under `/tmp/perf2bm-d0` (removed by `destroy`).

## What is here

| Path | What it is |
|---|---|
| `TEST-PLAN.md` | method, pass/fail rules, what the result can and cannot claim |
| `kit/bm-gui.sh` | the runner (control machine); `--help` lists commands and options |
| `kit/qube/` | qube-side scripts; the lab's `abmeas.py`, `redirect.py`, `wins.py`, `tray.py`, `qstate.sh` unchanged |
| `kit/dom0/` | dom0-side scripts; the lab's `d0check.py` unchanged |
| `kit/analyze.py` | logs to A/B table and verdicts |
| `kit/drivers/4.3.21-1.fc44/` | the two drivers and `SHA256SUMS` |
| `kit/LAB-SCRIPTS-PROVENANCE.txt` | sha256 of each reused lab script and its source |
| `patch/` | the patch (release4.3 variant) and the main variant |
| `build/` | one-command rebuild (`build.sh`), `out/VERSION/` logs and binaries |
| `dryrun/` | synthetic analysis test, container dry run, their logs |

## What was built and checked here (no Xen)

| Check | Result | Evidence |
|---|---|---|
| Newest fc44 qubes-gui-agent | 4.3.21-1.fc44 in `current` and `current-testing`; none in `security-testing`; tag v4.3.21 = commit a7528d1 = release4.3 head | `build/out/4.3.21-1.fc44/repo-versions.txt` |
| Package provenance | SRPM and RPM sha256 match the repository metadata; RPM signatures verify with the Qubes R4.3 signing key | `provenance.txt`, `signatures.txt` |
| Patch applies | cleanly, no fuzz; the patch's pre-image blob `d8b1a9f` is the 4.3.21 `dummy_driver.c` | `patch-check.log` |
| Drivers | stock `960ee301...ebba`, patched `ad6637bd...0e72`; built twice with identical sha256 | `SHA256SUMS`, `build-run*.log` |
| Build recipe | the spec's `make appvm` rule for the driver, Fedora 44 `%set_build_flags`, gcc 16.2.1, xorg-x11-server-devel 21.1.26 | `build-stock.log`, `build-env.txt` |
| Stock rebuild vs shipped | same instructions (0 of 2891 lines differ with addresses masked), same dynamic symbols | `compare.txt` |
| Patched vs stock | only `qubes_create_pixmap` changes (579 to 587 bytes): a compare with 2 (`CREATE_PIXMAP_USAGE_BACKING_PIXMAP`) and a branch to `fbCreatePixmap` | `compare.txt` |
| Patch unit test, Fedora 44 | see finding 1: strict build fails before and after; with one pre-existing diagnostic kept as a warning, stock fails 15 checks and patched passes all | `unit-test-*.log` |
| One-command rebuild, another version | `build/build.sh 4.3.19-1.fc44`: signatures OK, patch applies cleanly, drivers built (the unit test needs the 4.3.21 `DestroyPixmap` hook and does not build there) | `build/out/4.3.19-1.fc44/` |
| Script syntax | `bash -n`, Python parse and shellcheck | `dryrun/logs/syntax-check.log` |
| Analysis | synthetic clean and faulty runs reach the expected verdicts (22 of 22 checks) | `dryrun/logs/synthetic-check.log` |
| Runner plumbing | `bm-gui.sh push` with stand-ins for `ssh` and `qvm-run` that run the command strings through bash: files land in the qube layout, sha256 verified, version read from the RPM database, wrong `-v` and bad arguments refused | `dryrun/logs/plumbing.log` |
| Container dry run | see below | `dryrun/logs/xorg-container/` |

## Not run, because it needs the host

- Anything with Xen, dom0 or `qvm-*`: `preflight`, `create`, the e2e mode, the window check in dom0,
  screenshots, `restore`, `destroy`. `push` ran only against stand-ins for `ssh` and `qvm-run`.
- Real grant allocation. The container dry run replaced libxengnttab with a stand-in; its CPU numbers
  say nothing about Xen.
- Hashing the loaded driver through `/proc/PID/map_files`. A rootless container may not open it, so
  the dry run hashed the mapped path (the log says `via=path`). On the host it must say `via=map_files`.

## Findings to know before the run

1. **The patch's unit test does not compile on Fedora 44.** Its Makefile builds the driver source with
   `-Wall -Werror`. gcc 16 reports the pre-existing variable `Base` in `DUMMYAdjustFrame()` as set but
   not used, so `make check` stops before testing anything. Kept as a warning only
   (`CFLAGS=-Wno-error=unused-but-set-variable`), the test fails 15 checks on stock 4.3.21 and passes
   on the patched source. The pull request needs a small change in the test Makefile or the driver.
2. **The lab's private-Xorg method cannot load the shipped driver.** The lab deleted
   `Load "glamoregl"` from the config. Drivers built with Fedora's flags bind every symbol at load
   time and then fail with "undefined symbol: glamor_egl_create_textured_pixmap_from_gbm_bo". The lab's
   own builds did not use `-z now`. The kit keeps the line.
3. **dom0 versions differ by repository.** qubes-gui-daemon is 4.3.18 in dom0 `current` and 4.3.20 in
   `current-testing` and `security-testing`. `preflight` records what the host has.
4. **The raw XEMBED tray icon of `wins.py` showed black in dom0 even with the stock driver** in the lab.
   The kit judges the GTK status icon of `tray.py` instead and only lists the raw one.
5. **Python GTK3 was never shown working in fedora-44-xfce.** The lab's `tray.py` run never happened.
   In a minimal Fedora 44 container, `from gi.repository import Gtk` failed until `gobject-introspection`
   was installed (missing `xlib-2.0.typelib`). `push` checks this in the qube; see "You need" above.

## Container dry run

What ran: Fedora 44's own Xorg 21.1.26 in a capped container, with the files of the shipped 4.3.21 RPM
installed. The kit's `private-window.sh`, `workload.sh` and `measure.sh` ran with the lab's `abmeas.py`
and `wins.py`. A small `LD_PRELOAD` stand-in for libxengnttab (`dryrun/xorg-container/fakegntalloc.c`)
maps memory from a file named `/dev/xen/gntalloc` at offsets that only grow, like the gntalloc driver,
so the lab's churn counter works unchanged. Windows were 10 s long after 8 s of warm-up.

| Load | New grant mappings in 10 s, stock / patched | Stock index advance | Live grant mappings, stock / patched | Same work |
|---|---|---|---|---|
| idle | 0 / 0 | - | 1 / 0 | - |
| term | 51 / 0 | 26.5 MB/s | 70 / 1 | terminal CPU 0.9 % / 0.9 % |
| gtkimg | 157 / 0 | 71.9 MB/s | 24 / 1 | 27.8 / 28.2 frames/s |
| browser, 3 pairs | 0 / 0 | - | 10 / 1 | 28.1 / 28.6 frames/s |

- Both drivers load and run in Fedora 44's Xorg. Every window recorded the intended driver hash.
- The scripts, the measurement and `analyze.py` work end to end for all four loads (8 of 8 windows valid).
- With the real X server code, the patched driver stops the per-frame grant allocations of the terminal
  and GTK loads, and long-lived pixmaps are no longer granted either.
- The lab's window kinds give identical pixels with both drivers (normal resized and remapped with a
  client pixmap, ARGB, override-redirect, shaped). Stock grants 5 mappings, patched only the 4 window
  backing pixmaps, as in the lab.
- A single browser pair once showed 29.2 against 19.9 frames/s. Three pairs gave 28.1 [25.1-31.4]
  against 28.6 [26.0-30.3] and Xorg CPU "no clear difference" (-2 %), so that pair was noise on a busy
  shared host. The host run uses 3 pairs and flags a real drop.
- This says nothing about Xen costs: the CPU numbers come from the stand-in on a shared, loaded host.

Earlier attempts are kept as evidence for findings 2 and 5:
`dryrun/logs/attempt-1-no-glamoregl/` and `dryrun/logs/attempt-2-no-gobject-introspection/`.

Re-run any dry run on the AWS host (each container is capped at 3 GB and 4 CPUs and removed after):

```bash
cd <lab-run>/gui
bash dryrun/xorg-container/run.sh                       # all loads, one pair, window kinds (~6 min)
WORKLOADS=browser PAIRS=3 WINCHECK=0 LOGDIR=xorg-container-browser-3pairs bash dryrun/xorg-container/run.sh
bash dryrun/plumbing/run.sh                             # bm-gui.sh push through ssh/qvm-run stand-ins
python3 dryrun/synthetic/make_synthetic.py dryrun/synthetic/out && python3 dryrun/synthetic/check_synthetic.py dryrun/synthetic/out
```

## What to send back

The whole results directory. Start with `RESULTS.md`; the screenshots are in
`dom0/wincheck/shots-stock/` and `shots-patched/`.
