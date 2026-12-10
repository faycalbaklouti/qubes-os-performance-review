# Fork-server measurement kit: build record

This directory holds the stock and patched copies of the two files changed by the patch "Start qrexec fork server before processing autostart entries". They are for qubes-gui-agent 4.3.21-1.fc44 (Qubes OS R4.3, Fedora 44 VMs).
The patch applied unchanged. The stock files come from the official signed RPM. The patched files are byte-identical to the files in a full rebuild of the patched source.

## Versions

Checked 2026-12-10 09:48:34 UTC in the Qubes R4.3 VM repos for Fedora 44 (`https://yum.qubes-os.org/r4.3/<repo>/vm/fc44`). dnf checked package and repo metadata signatures (gpgcheck=1, repo_gpgcheck=1).

| Package | current | current-testing | security-testing |
|---|---|---|---|
| qubes-gui-agent | 4.3.21-1.fc44 | 4.3.21-1.fc44 | not present |
| qubes-core-agent | 4.3.48-1.fc44 | 4.3.48-1.fc44 | 4.3.48-1.fc44 |
| qubes-core-qrexec | 4.3.15-1.fc44 | 4.3.15-1.fc44 | not present |

Every package built from the gui-agent sources has the same version in current and current-testing. These are qubes-gui-agent, -xfce, -selinux, -debuginfo, -debugsource, qubes-gui-vnc, pulseaudio-qubes and pipewire-qubes. The newest versions are in logs/repo-latest.txt, and every version in each repo is in logs/repoquery.txt.
Because current and current-testing ship the same version, there is only one overlay.

## Source and patch

- Source: tag v4.3.21 of https://github.com/QubesOS/qubes-gui-agent-linux, commit a7528d157abea4fef71dacf64bb1981e24ef1a1d. At build time this commit was also the head of release4.3.
- Tag signature: good, made with Marek Marczykowski-Górecki's Qubes signing key 0064428F455451B3EBE78A7F063938BA42CFA724. The Qubes Master Signing Key certifies that key (master fingerprint 427F11FD0FAA4B080123F01CDDFA1A3E36879494, pinned in scripts/inner.sh). See logs/tag-verify.txt and logs/keys.txt.
- applied.patch is an unchanged copy of `<lab-run-0>/patches/qubes-gui-agent-linux/0001-Start-qrexec-fork-server-before-processing-autostart.patch` (sha256 d5563634db1735f6c463b58346c395ab36fd551fbb45edea5abb9259329d9369). `git apply --check` passed and `git am` applied it with no changes. The release4.3 copy differs only in its mbox `From <commit>` line.
- Both files are identical at v4.3.21 and at upstream main 2ff799ab85421dcbb34a2983c8c4e23dd611fc28.

## Rebuilt RPMs

rpms/ holds 10 binary RPMs and 2 SRPMs with release `1.perf2fork.fc44`, so they cannot be confused with the official `1.fc44` build.
Both VM specs were built (gui-agent.spec and gui-agent-vm.spec), as the Qubes builder does for VMs. They were built with rpmbuild in a registry.fedoraproject.org/fedora:44 container (rpm 6.0.2, dnf5 5.4.9).
Build dependencies came from Fedora 44 (fedora and updates) plus Qubes R4.3 current.
The specs come from rpm_spec/*.spec.in. @VERSION@ was filled from the `version` file and @CHANGELOG@ with one entry naming the patch. The Release line is a fixed `1`, so `.perf2fork` was inserted before `%{?dist}`. The generated specs and the full build log are in logs/.

## Overlay files

| File | Mode | Stock sha256 | Patched sha256 |
|---|---|---|---|
| /usr/bin/qubes-session | 0755 | 4d6186949c3ca7f7b6b24cb88878090d9e82b1181ea07c4ef42ce4295df47862 | c5714b0ab912ab786076b6d5eb6b657ba9754a6efafa672f2383e1c57c4b75e1 |
| /etc/xdg/autostart/qubes-qrexec-fork-server.desktop | 0644 | 8a815a54dcdd9a00a7a67680671cf0d46927c2f14b73ac8ccc7823f9176c89f9 | ba54109a3733a129440c6407295981430e97450c6b0e4d373998647005f2bfd6 |

- overlay/stock/ was extracted with rpm2cpio from official/qubes-gui-agent-4.3.21-1.fc44.x86_64.rpm, downloaded from current-testing.
- Both files belong to the binary package qubes-gui-agent. This was checked with `rpm -qlp` on the official RPM and with the repo file lists (logs/official-filelist.txt, logs/file-owners.txt).
- overlay/patched/ is the stock files with applied.patch applied (`git apply`).

## What was verified

- Keys: the Qubes OS Release 4.3 Signing Key (F3FA3F99D6281F7B3A3E5E871C3D9B627F3FADA4) from keys.qubes-os.org has a good certification by the pinned master key.
- Official RPM: `rpm -K` reports "digests signatures OK" with that key (logs/rpm-K.txt).
- Stock vs. source tag: the desktop file is byte-identical to v4.3.21.
- qubes-session is **not** byte-identical to the source. Line 1 is `#!/bin/bash --` in git and `#!/usr/bin/bash --` in the RPM. rpmbuild on Fedora makes this change with its brp-mangle-shebangs step (see logs/build.log). Running that tool on the v4.3.21 file gives a copy that is byte-identical to the stock file.
- Patched vs. rebuilt RPM: both patched files are byte-identical to the files in rpms/qubes-gui-agent-4.3.21-1.perf2fork.fc44.x86_64.rpm.
- Modes: both RPMs list the files as -rwxr-xr-x and -rw-r--r--, and the overlay keeps those modes.
- Every check result is in logs/checks.txt.

## Rebuild

`./rebuild.sh NEW_OUTPUT_DIR` repeats the source, build and overlay steps from scratch. It runs in a fresh `perf2bm-fork-rebuild` container (3 GiB, 4 CPUs, removed on exit), pinned by version.env. It then compares the four overlay files with SHA256SUMS.
It was run once, from 09:58 to 10:04 UTC on 2026-12-10, into rebuild-check-1/. All four overlay files matched, the tag still pointed to the same commit, and the same 12 RPM file names came out.
The compiled binaries in the RPMs are not expected to be bit-for-bit reproducible, so RPM hashes are not compared. rebuild-check-1/ is not listed in SHA256SUMS.

## Not verified

- Nothing was installed or run in a Qubes VM. This kit only prepares the files.
- The rebuilt binaries were not compared with the official binaries.
- The official RPM was downloaded only from current-testing. current lists the same NEVRA, but that copy was not downloaded separately.
- The fedora:44 image was used as cached on the host (logs/image.txt) and was not pulled again.

## Files

- version.env: pinned versions and overlay hashes, shell-sourceable.
- SHA256SUMS: every file here except itself and rebuild-check-1/.
- build-info.env: the raw result of the build step, including the tag signature result.
- rpms/, official/, overlay/, applied.patch, keys/ (the downloaded Qubes keys), logs/.
- scripts/inner.sh: the steps that run inside the container. The scripts/job-*.sh files drove the first build, and scripts/finalize.sh writes version.env and SHA256SUMS.
- logs/job-build-attempt1.log: the first build run. It stopped at the strict byte comparison of qubes-session, before the shebang rewrite was handled.
