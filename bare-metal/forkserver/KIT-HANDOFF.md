# HANDOFF: bare-metal kit for the "fork server before autostart" change

**Bottom line.** The kit is ready to run as soon as a bare-metal Qubes OS R4.3.2 host is up. You need SSH to dom0 as root and a logged-in dom0 desktop; then one command runs preflight, set-up, the interleaved A/B rounds and the report. Nothing here has run on Xen or Qubes yet. Everything that can run without them was dry-run in a capped Fedora 44 container on the AWS host; section 4 lists those results and what they do not cover.

Location: this directory

| Path | What it is |
|---|---|
| `TEST-PLAN.md` | What is measured, pass/fail criteria, what a result can and cannot claim |
| `build/` | Package versions, the patched files (overlay), the rebuilt RPMs, `rebuild.sh`, `BUILD.md` |
| `kit/` | Controller scripts (`00`-`90`, `run-all.sh`), `dom0/` payload, `guest/` installer |
| `analysis/` | `analyze.py` (A/B tables and verdicts), `make-synthetic.py` (dry-run data) |
| `dryrun/` | Container dry run (`run-dryrun.sh`), mock dom0, logs in `out-*/` |

## 1. Correction to the review's premise (read before interpreting results)

The review expected the change to slow down preloaded disposables, because "dom0 pauses a preload as soon as `qubes.WaitForSession` returns". That is how upstream `main` works, not R4.3.2:

- R4.3.2 dom0 ships `qubes-core-dom0` 4.3.53 (current and current-testing, checked 2026-12-10). It pauses a preload after `qubes.WaitForRunningSystem` only.
- `qvm-start-daemon` (4.3.36) starts no GUI daemon for a preload until it is used.
- `qubes-gui-agent` 4.3.21 waits for the GUI daemon before it starts Xorg.

So on R4.3.2 the session, autostart and the fork server most likely start only at first use, in both arms. The change should then speed up first use rather than slow it down. The regime the review worried about needs core-admin `83769864` and gui-agent `61f1606`; both are `main`-only (Qubes 4.4). The kit records the regime in every preload run (`session_before_pause`) instead of assuming it.

The patch's commit message states the `main` behaviour. If the patch is ever proposed for `release4.3`, that paragraph needs rewording.

The task pointed to README section 5 for background. That section covers unrelated side findings; the fork server material is finding 5 in section 1 and item 3 in section 3.

## 2. What was built and verified

**Versions** (`build/version.env`, Qubes R4.3 VM repos for fc44, metadata and package signatures checked, 2026-12-10 09:48 UTC):

| Package | current | current-testing | security-testing |
|---|---|---|---|
| qubes-gui-agent | 4.3.21-1.fc44 | 4.3.21-1.fc44 | none |
| qubes-core-agent | 4.3.48-1.fc44 | 4.3.48-1.fc44 | 4.3.48-1.fc44 |
| qubes-core-qrexec | 4.3.15-1.fc44 | 4.3.15-1.fc44 | none |

**Build** (`build/BUILD.md`):

- Source: tag `v4.3.21` = `a7528d157abea4fef71dacf64bb1981e24ef1a1d`. The tag signature verified against a key certified by the Qubes Master Signing Key.
- The patch applied unchanged with `git am`. Both files are identical at `v4.3.21` and upstream `main` `2ff799a`.
- 12 RPMs were built in a capped `fedora:44` container, with release `1.perf2fork.fc44` so they cannot be mistaken for official builds.
- The official `qubes-gui-agent-4.3.21-1.fc44` RPM passed `rpm -K` against the Qubes 4.3 key.
- The overlay (what the measurement installs) is the official RPM's two files, unpatched and patched:

| File | Stock sha256 | Patched sha256 |
|---|---|---|
| `/usr/bin/qubes-session` (0755) | `4d6186949c3ca7f7b6b24cb88878090d9e82b1181ea07c4ef42ce4295df47862` | `c5714b0ab912ab786076b6d5eb6b657ba9754a6efafa672f2383e1c57c4b75e1` |
| `/etc/xdg/autostart/qubes-qrexec-fork-server.desktop` (0644) | `8a815a54dcdd9a00a7a67680671cf0d46927c2f14b73ac8ccc7823f9176c89f9` | `ba54109a3733a129440c6407295981430e97450c6b0e4d373998647005f2bfd6` |

- The patched files are byte-identical to those in the rebuilt RPM.
- The stock `qubes-session` differs from the git file only in its first line. Fedora's build rewrites `#!/bin/bash --` to `#!/usr/bin/bash --`, which is why the overlay starts from the shipped file.
- One-command rebuild: `bash build/rebuild.sh <new-output-dir>`. It uses a capped `perf2bm-fork-rebuild` container, removed at the end. It ran once (`build/rebuild-check-1/`), and all four overlay hashes matched. RPM binaries are not expected to be bit-for-bit reproducible.
- The measurement installs the overlay, not the rebuilt RPM. That way arm B differs from arm A in exactly two files, with no recompiled binaries.

**Kit:** see `TEST-PLAN.md` sections 2-4 for the set-up, scenarios and criteria. Summary:

- Two clones of `fedora-44-xfce` (stock and patched), each with an AppVM, a preloading disposable template and a non-preloading one.
- Interleaved A/B runs, `ROUNDS=10` per scenario.
- dom0 times are taken with `$EPOCHREALTIME`. "Window mapped" is the X `MapNotify` for the qube's window on dom0's X server.
- Guest times use the qube's uptime clock, from trace wrappers that are identical in both arms.
- The analysis gives per-round paired differences with median and min..max, plus PASS/FAIL verdicts.

## 3. How to run it (exact commands)

On the bare-metal host, once:

1. Install Qubes OS R4.3.2 and update with security-testing enabled. Check the repo ids with `dnf repolist --all` first.
   - dom0: `sudo qubes-dom0-update --enablerepo=qubes-dom0-security-testing`
   - Template: `qvm-run -p -u root fedora-44-xfce 'dnf -y --enablerepo=qubes-vm-r4.3-security-testing upgrade'`, then `qvm-shutdown --wait fedora-44-xfce`
2. Allow `ssh root@<host>` into dom0 (your own set-up; the kit does not change it).
3. Log in to the dom0 desktop on the physical screen, leave it unlocked, and do not use the machine during the run.

On the controller (the AWS host, or any machine with ssh, python3 and tar):

```bash
rsync -a aws:./ ./forkserver/   # skip when running on the AWS host
cd forkserver
cp kit/config.env.example kit/config.env    # set DOM0=root@<host>; other values are the TEST-PLAN defaults
kit/00-preflight.sh                         # must end with "PREFLIGHT: OK"
RUN_ID=$(date -u +%Y%m%dT%H%M%SZ) kit/run-all.sh
# report: results/$RUN_ID/REPORT.md  (also runs.jsonl, runs.csv, summary.json, raw/)
kit/90-restore.sh                           # remove all p2f-* qubes, check fedora-44-xfce unchanged
kit/90-restore.sh --purge                   # optional: also delete /root/perf2fork in dom0 (results are copied first)
```

- Step by step instead of `run-all.sh`: run `kit/10-setup.sh`, then `RUN_ID=<id> kit/20-measure.sh`, then `RUN_ID=<id> kit/30-collect.sh`.
- Resume after an interruption: rerun `20-measure.sh` with the same `RUN_ID`; it skips runs that already have a record.
- Expected time: about 10 minutes of set-up plus 30-60 minutes of measurement.
- The kit writes only `/root/perf2fork` in dom0, plus qubes named `p2f-*` that carry the tag `perf2fork`. It installs nothing in dom0 and never starts or changes `fedora-44-xfce`.

## 4. Dry runs (container on the AWS host, no Xen)

Command: `bash dryrun/run-dryrun.sh` on the AWS host. It runs everything in one `perf2bm-fork-dryrun` container (`fedora:44`, `--memory 3g --cpus 4`, removed afterwards). Final run, all PASS: `dryrun/out-20261210T101150Z/` (`SUMMARY.txt`, `dryrun.log` and one log per check).

| Check | Result | What it shows |
|---|---|---|
| `bash -n`, every shell script (kit, dryrun, build) | PASS | Syntax |
| `shellcheck -x`, every shell script | PASS (no errors or warnings, info notes only) | Common shell bugs |
| `py_compile`, every Python file | PASS | Syntax |
| Synthetic "gain" data (R4.3-like) through the real `p2f-emit.py` and `analyze.py` | PASS: V1-V4, M1, M4 all PASS; the 3 planted bad runs were excluded | Data path and verdict logic |
| Synthetic "regression" data (4.4-like preload) | PASS: V2 is FAIL as planted, the rest PASS | The criteria catch a real regression |
| X11 watcher on Xvfb without a window manager | PASS, 4 of 4 cases | Right qube reported, others ignored, timeout; latency under 1 ms |
| X11 watcher on Xvfb with openbox (reparenting) | PASS, 4 of 4 cases | Finds the qube window inside the manager's frame |
| Watcher `--check` with no display | PASS (exit 3, error JSON) | Clean failure |
| Template installer on a fake template layout: arm a, arm b, a modified file | PASS | Hashes and modes per arm, wrappers keep output and exit codes, trace lines, MANIFEST, collector JSON, refusal on mismatch |
| Controller and dom0 scripts end to end against a mock dom0 (`dryrun/mock/`), `ROUNDS=2` | PASS | Preflight, setup, 12 runs (3 scenarios x 2 arms x 2 rounds), every window seen, preloads used and refilled, report written, restore OK, purge done |

Not run anywhere, because it needs a real Qubes host:

- the real `qvm-*` tools and their exact output;
- qubesd's preload handling (create, pause, use, refill), and the admin API calls and event names in `p2f-qwait.py`;
- `qubes-guid` windows on dom0's X server under xfwm4;
- the collector against a real qube journal (session-target message, pause gap);
- the trace wrappers run by qrexec inside a real qube;
- `xfce4-terminal --disable-server` as the probe;
- the idle gate with real `xl` numbers;
- every timing.

The mock only proves the control flow. On the real host, the first check is the set-up warm-up: it opens the probe in every test qube and stops if a window does not reach dom0.

## 5. What remains

1. Run the kit on the bare-metal host (section 3) and read `REPORT.md` against `TEST-PLAN.md` section 4.
2. If the preload runs show `session_before_pause` = 0 (the expected R4.3 regime), the review's preload concern for `main`/4.4 is still unmeasured. Testing it needs a dom0 with core-admin `main` and a template with gui-agent 4.4, which is outside R4.3.2 and this kit.
3. Not covered by the kit: Debian and Whonix templates, GuiVMs, qubes with a netvm, many-core or low-end machines.

## 6. Housekeeping

- Containers: `perf2bm-fork-build` and `perf2bm-fork-rebuild` (build, both removed by the build step), and `perf2bm-fork-dryrun` (each dry run, `--rm` plus a trap). All ran with `--memory 3g --cpus 4`.
- Nothing outside `forkserver/` on the AWS host was changed. Two exceptions: `git fetch` in this session's own clones under `<run-u>/clones/`, and reading the old review's notes.
- No git push, PR, public post or GitHub write was made.
- After the build, line 3 of `build/scripts/job-rebuild.sh` got `|| exit 1` (shellcheck SC2164). Its entry in `build/SHA256SUMS` was updated to match.
- Integrity: `KIT-SHA256SUMS` lists the sha256 of every kit, analysis, dryrun and doc file as handed over. `build/SHA256SUMS` covers `build/`; check it from inside `build/`.
