# qrexec-io: per-call overhead of qrexec and the data paths built on it

Area `qrexec-io` of the broad Qubes OS 4.3 desktop performance review (2026-12-08).
Upstream code: the shallow clones in `aws:/srv/qubes-lab/runs/perf-broad-20261208/src/`
(qubes-core-qrexec af10573, qubes-linux-utils caf6beb, qubes-core-agent-linux 573c5c0,
qubes-core-admin 73933dd, qubes-core-admin-client 9bd168a, qubes-app-linux-usb-proxy e15ab90,
qubes-desktop-linux-common 992d022, qubes-gui-daemon 4d8c251). The file-copy files are
identical between qubes-linux-utils v4.3.19 (installed in the Fedora 44 qubes) and main.

Scripts and raw logs: `aws:/srv/qubes-lab/runs/perf-broad-20261208/qrexec-io/{scripts,logs}`
(3.5 MB in total). The proposed library diff: `.../qrexec-io/filecopy-crc-buffer.diff`.

Prior work not redone: qubes-core-qrexec#257 (fallback to default buffers), #258 (one vchan
write/read per message; helped in the lab, not on real hardware), qubes-core-agent-linux#706
(qvm-connect-tcp with 256 KiB buffers, x2.0 to x2.6 on real hardware), qubes-vmm-xen#224.

## Evidence tiers used

- **real HW**: measured on the reviewer's machine (`disp4869`, a Fedora 44 disposable on real
  Qubes OS 4.3 hardware, Intel Core Ultra 7 270K Plus, qubes-utils-libs 4.3.19, zlib-ng 2.3.3),
  either read-only journal and /proc observation or a user-space microbenchmark that touches only
  /tmp, /dev/shm and its own processes.
- **real HW (openQA)**: public results of `system_tests_qrexec_perf` on openQA machine `hw1`
  (medians of the 10 devel jobs 205719 to 207962, file `system_tests-perf_test_results.txt`;
  500 qube-to-qube calls per test, `qubes-core-admin/tests/qrexec_perf.py`).
- **lab**: the nested lab (Xen 4.19.6 in KVM), throwaway qube `pb-qrx-1` (fedora-44-xfce).
- **AWS host**: user-space microbenchmark on the lab's AWS host (a KVM guest, not nested).
- **source**: code reading only.

**Lab state, please read:** from 00:28 to 01:45 UTC the lab was saturated by other sessions.
`xentop` showed every domU at 85 to 105 % CPU; inside the idle `pb-qrx-1`, `/proc/stat` showed
about 54 % hardirq, 34 % steal and 11 % idle; the qube needed 6.5 minutes to boot and latency
p90 values were seconds. Lab timings below are therefore indications only. What I use from the
lab is: syscall counts, CPU ratios between variants run back to back, and functional results.

## Ranked findings

| # | Finding | Evidence | Typical-desktop impact | Fix | Security |
|---|---------|----------|------------------------|-----|----------|
| 1 | File copy (qvm-copy/qvm-move, qvm-copy-to-vm, dom0 updates) computes CRC-32 one byte at a time and moves data 4 KiB per syscall on both ends | real HW microbenchmark, lab syscall counts, lab live interop test | the endpoints alone cap at ~390 MB/s and burn ~2 CPU-s per GiB on each side; after the fix 1.7 to 2.4 GB/s, 0.2 / 0.4 CPU-s per GiB | `crc32_z()` from zlib (or slice-by-8) + 64 KiB buffer in `copy_file()` (2 lines + 1 function body) | no parsing or validation change, same wire format and CRC values (verified with mixed ends) |
| 2 | Bulk qube-initiated transfers still use 64 KiB vchan buffers (qvm-copy, file-manager copy, USB proxy) | source; projection from prior real-HW raw numbers (x3.3) | after #1, large copies could go up to ~3x faster (unverified end to end) | `--buffer-size=262144` in qvm-copy gated on the gntalloc limit as in #706; USBAttach after a USB test | qube side only, grant pages of the calling qube, #257 fallback |
| 3 | Root and `nogui:` service calls go through PAM + a login shell: +55 to 60 ms per call on Fedora 44 | real HW (openQA, journal timeline, microbenchmark), lab | rare on a desktop (8 PAM sessions in 8 days in this disposable), more during updates, suspend/resume, USB attach | no zero-risk patch; data for QubesOS/qubes-issues#9693 | options change per-call session semantics, maintainers' call |
| 4 | tinyproxy (updates proxy in sys-net) relays 2 KiB per read: 3 syscalls per 2 KiB | lab strace counts, source | ~1.5M syscalls per GiB of template updates in sys-net; low (network-bound, infrequent) | newer tinyproxy (master already uses 64 KiB buffers) | NetVM-internal, no Qubes boundary involved |
| 5 | GUI app launches run qubes.WaitForSession twice (separate call from `qvm-run`, then again inside the agent for wait-for-session services) | source, real HW script cost, lab | ~8.5 ms (script) + one extra qrexec call (~20 ms) per app launch from the menu on real HW | agent: check the fork-server socket instead of spawning the script; or qvm-run: skip its call for `--service` | qube side or dom0 client tool only, dom0 validation unchanged |

---

## 1. File copy: byte-at-a-time CRC-32 and 4 KiB I/O on both ends

**Code (qubes-linux-utils caf6beb, library `libqubes-rpc-filecopy.so.2`):**
- `qrexec-lib/copy-file.c:12-38` `copy_file()`: `char buf[4096]` (line 14); per 4 KiB one `read()`,
  one `Crc32_ComputeBuf()` (line 30), one `write_all()`. Used by the sender for every file
  (`pack.c:171`) and by the receiver (`unpack.c:232`).
- `qrexec-lib/crc32.c:50-101` `Crc32_ComputeBuf()`: Sarwate table loop, one table lookup per byte
  with a serial dependency (line 99).
- Users: `qfile-agent` and setuid `qfile-unpacker` in qubes (qubes-core-agent-linux
  `qubes-rpc/`), and in dom0 `qfile-dom0-agent` (qvm-copy-to-vm) and `qfile-dom0-unpacker`
  (dom0 updates, `qubes.ReceiveUpdates`), qubes-core-admin-linux `file-copy-vm/`, `dom0-updates/`.

**Why it wastes CPU:** the CRC loop runs at ~640 MB/s (real HW) and the 4 KiB loop costs
~525 000 syscalls per GiB on each end. Both ends compute the CRC over all data.

**Evidence.**

CRC function alone (`crcbench.c`, upstream `crc32.c` compiled unchanged, `-O2`; 20 000 random
chained slices give identical values for all three implementations):

| implementation, fed in 4 KiB chunks | real HW (Core Ultra 7 270K Plus, zlib-ng 2.3.3) | AWS host (Xeon 6975P-C, zlib 1.3) |
|---|---|---|
| qrexec-lib `Crc32_ComputeBuf` | 637 to 654 MB/s, 1.58 to 1.60 CPU-s/GiB | 469 MB/s, 2.29 CPU-s/GiB |
| slice-by-8 (in-tree alternative) | 3.0 GB/s, 0.34 CPU-s/GiB | 2.1 GB/s, 0.51 CPU-s/GiB |
| zlib `crc32()` | 10.2 to 11.3 GB/s, 0.09 to 0.10 CPU-s/GiB | 3.5 GB/s, 0.30 CPU-s/GiB |

The library's packer and unpacker (`fcbench.c`: `qfile_pack_init`/`do_fs_walk` and
`do_unpack_ext` of the real library, connected by two socketpairs as qrexec does; sparse 128 MiB
source, tmpfs destination; library chosen with `LD_LIBRARY_PATH`), real HW, 3 rounds each
(`logs/fcbench-realhw.txt`):

| library | throughput | sender CPU-s/GiB | receiver CPU-s/GiB |
|---|---|---|---|
| installed qubes-utils-libs 4.3.19 | 373 to 395 MB/s | 1.95 to 1.97 | 2.21 to 2.23 |
| same source rebuilt (stock) | 352 to 384 MB/s | 2.01 to 2.08 | 2.28 to 2.39 |
| 64 KiB buffer only | 399 to 441 MB/s | 1.80 to 1.83 | 2.00 to 2.07 |
| zlib CRC only | 943 to 1333 MB/s | 0.34 to 0.49 | 0.59 to 0.81 |
| **both** | **1732 to 2439 MB/s** | **0.20 to 0.21** | **0.36 to 0.40** |

AWS host, 1 GiB, 3 rounds: stock 352 to 374 MB/s (2.85 / 2.86 to 3.05 CPU-s/GiB), both 1440 to
1760 MB/s (0.58 to 0.63 / 0.58 to 0.72) (`logs/fcbench-aws-host.txt`).

Lab, in `pb-qrx-1`, the real `qfile-agent` and setuid `qfile-unpacker` binaries (as root, so that
`LD_LIBRARY_PATH` applies), SELinux enforcing, 64 MiB under `strace -f -c`
(`logs/strace-pipe-lab.txt`): stock sender 32 851 syscalls (16 395 read, 16 387 write), receiver
33 083 (16 401 read, 16 387 write); both changes: sender 2 140, receiver 2 502, i.e. 15x fewer.
Timing in the loaded lab (128 MiB, 2 rounds, `logs/pipe-lab.txt`): installed library 4.87 / 5.18
CPU-s/GiB, both changes 1.08 / 1.50.

Lab, live through the real `qubes.Filecopy` service (`logs/interop-lab.txt`): dom0's stock
`qvm-copy-to-vm` (old CRC code, which compares the receiver's CRC at the end) to `pb-qrx-1` with
the patched library bind-mounted over `/usr/lib64/libqubes-rpc-filecopy.so.2`: exit 0 and identical
SHA-256 of 16 MiB of random data, twice (stock receiver control: exit 0). Negative control with a
receiver library whose CRC is deliberately off by one bit: `File transfer failed: checksum
mismatch`, exit 1. So the check is live and zlib's CRC equals the old one on the wire.

Lab end to end, dom0 to `pb-qrx-1`, 256 MiB, tmpfs destination (`logs/e2e-lab-1.txt`): stock
receiver 56 and 64 MB/s, patched receiver 63 and 63 MB/s (a third round stalled at 8 and 1 MB/s
because of the lab load). No difference is visible there: the nested dom0-to-qube qrexec path at
~60 MB/s is the limit, and the dom0 sender stays stock. **No end-to-end speed-up is claimed from the
lab.**

Upstream data point (real HW, QubesOS/qubes-issues#5866, comment of 2026-11-03): qvm-copy
between two RAM-backed qubes and from dom0 runs at ~242 MiB/s.

**Typical-desktop impact.** Today a large copy is limited both by the 64 KiB vchan (2394 to 2899
Mbit/s raw on real HW in the earlier gist, Part 4) and by these endpoints (~390 MB/s, ~2 CPU-s/GiB
each). With the fix the endpoints use ~3.6 CPU-s less per GiB copied (both qubes together, real
HW), e.g. ~14 CPU-s less for a 4 GiB ISO, and stop being a limit; the wall-time gain without
Finding 2 is bounded by the 64 KiB vchan (expected modest, not measured). dom0 should also spend
less CPU on dom0 updates (`qfile-dom0-unpacker`, ~1.8 CPU-s per GiB if the receiver-side saving
measured in a qube carries over) and on `qvm-copy-to-vm` from dom0 (`qfile-dom0-agent`).

**Minimal fix** (`filecopy-crc-buffer.diff`, against main; builds with the upstream
`-Wall -Wextra -Werror`):
```diff
--- a/qrexec-lib/copy-file.c
+++ b/qrexec-lib/copy-file.c
@@ int copy_file(int outfd, int infd, long long size, unsigned long *crc32)
-    char buf[4096];
+    char buf[65536];
--- a/qrexec-lib/crc32.c
+++ b/qrexec-lib/crc32.c
+#include <zlib.h>
 unsigned long Crc32_ComputeBuf( unsigned long inCrc32, const void *buf,
                                        size_t bufLen )
 {
-    static const unsigned long crcTable[256] = { ... };
-    ... table loop ...
+    /* Same CRC-32 (IEEE 802.3, reflected, pre- and post-inverted) as the
+     * former table loop, computed by zlib, which is several times faster. */
+    return crc32_z(inCrc32, buf, bufLen);
 }
--- a/qrexec-lib/Makefile
+++ b/qrexec-lib/Makefile
-	$(CC) -shared $(LDFLAGS) -Wl,-soname,$@ -o $@ $^
+	$(CC) -shared $(LDFLAGS) -Wl,-soname,$@ -o $@ $^ -lz
```
Plus packaging build dependencies (zlib-devel / zlib1g-dev / zlib). If a new dependency is not
wanted, an in-tree slice-by-8 gives 3.0 GB/s on the same hardware. The diff also changes the same
4 KiB buffer in `ioall.c:100` `copy_fd_all()` (used by qvm-open-in-vm and vm-file-editor, no CRC);
that part is **not measured** and can be dropped.

**Security argument.** Invariants 1 and 3: the change computes the same checksum faster and reads
more bytes per syscall. No parsing, validation or path handling changes: the unpacker still
validates every name and symlink (`qubes_pure_validate_*_v2`), opens every path component with
`O_NOFOLLOW`, writes through `O_TMPFILE` + `linkat`, enforces size and file limits, and runs
chrooted after dropping privileges; `copy_file()` still reads at most `min(sizeof buf, remaining)`
so it never consumes the next header. The wire format and the CRC values are unchanged (live mixed
stock/patched test above). In dom0 (`qfile-dom0-unpacker`, `qfile-dom0-agent`) the change is the
same: zlib's `crc32_z` is a pure function over a bounded buffer with no parsing, and the larger
stack buffer is bounded by `sizeof`. No new mapping, channel or privilege. The CRC is not a
security control (a malicious peer can compute it), so making it faster removes nothing. Side note,
not claimed as a fix: zlib-ng computes it with carry-less multiplication instead of
data-indexed table lookups (#7546 called the old code "not constant-time").

**Regression risk:** low. zlib returns 0 for a NULL buffer; all callers pass real buffers (a
`if (!bufLen) return inCrc32;` guard can be added). Users of the static `%.a` target need `-lz`.
A 64 KiB stack buffer in `copy_file()` (callers are single-threaded programs).

**Upstream:** QubesOS/qubes-issues#5866 (open; marmarek pointed at `copy-file.c#L14` on
2026-02-06), #7546 "Make the qvm-copy checksum faster" closed as its duplicate. No PR found.

## 2. Bulk transfers started by a qube still use 64 KiB vchan buffers

The calling qube is the vchan server and picks the ring size (`qrexec-client-vm --buffer-size`,
`agent/qrexec-client-vm.c:102,122`; default 64 KiB, `agent/qrexec-agent-data.c:50`).
dom0-initiated calls always use 64 KiB (`daemon/qrexec-client.c:45`, no option). No upstream
caller passes `--buffer-size` today (grep over all cloned repos).

| path | ring owner (grant pages) | volume | recommendation |
|---|---|---|---|
| qvm-copy / qvm-move / qvm-copy-to-vm in a qube (`qubes-rpc/qvm-copy:111`), file managers' "Copy to other qube" (`qvm-copy-to-vm.gnome:36`) | source qube, one connection per copy | large files | add `--buffer-size=262144` when `/sys/module/xen_gntalloc/parameters/limit` ≥ 16384 (same gate as #706), together with Finding 1 |
| USB proxy, `qubes.USBAttach:12` in the frontend qube | frontend, one long-lived connection per device | USB storage, webcams | candidate: a 128 KiB+ usbip URB reply needs 2+ fills of a 64 KiB ring; needs a real-HW test (below) |
| updates proxy, `qubes-updates-proxy-forwarder@.service:5` | template, one per TCP connection | updates, network-bound | leave |
| `qubes.ReceiveUpdates`, `qubes-download-dom0-updates-finish.sh:18` | UpdateVM, **mapped by dom0** | dom0 updates | leave: a larger qube-to-dom0 mapping goes against invariant 1, and it is network-bound |
| dom0-initiated: qvm-copy-to-vm, qvm-backup/restore, qvm-template | dom0, fixed 64 KiB | large | leave (dom0 code and dom0 pages) |
| split-gpg, input proxy, qubes.GetDate, notifications | caller | tiny messages | no gain (the gist found no effect on 64-byte round trips) |
| qvm-connect-tcp | caller | streams | done in #706 |

**Evidence:** source reading plus projection. Real HW raw qrexec in the earlier gist (Part 4): 64
KiB 2394 / 2899 Mbit/s down/up, 256 KiB 7824 / 9732 Mbit/s (x3.3), with 47 % less qrexec CPU. With
Finding 1 the endpoints reach 1.7 to 2.4 GB/s on the same machine, so a copy could approach ~1 GB/s
if the destination storage keeps up. **Not measured end to end:** the lab has no policy that allows
a qube-to-qube bulk call without editing policy files, and dom0-to-qube calls use dom0's fixed 64
KiB. Verification on real HW: in a source qube with Finding 1 applied, time
`qvm-copy` of a 1 GiB file to a qube whose `~/QubesIncoming` is on tmpfs, with and without
`--buffer-size=262144` added to the `qrexec-client-vm` line of `/usr/bin/qvm-copy`; for USB, `dd`
1 GiB from an attached USB 3 stick in the frontend with and without the option in
`/etc/qubes-rpc/qubes.USBAttach`.

**Security argument:** qube-side scripts only; the larger ring is grant pages of the calling qube
(129 instead of 33 per connection), the same mechanism as today, no new channel; dom0 unchanged.
The gntalloc trade-off is the one documented in #706 (gate on the limit; #257 retries with 64 KiB
if allocation still fails).

**Upstream:** copy speed in general is QubesOS/qubes-issues#5866; no issue or PR found for the
buffer size of qvm-copy or the USB proxy.

## 3. Root and `nogui:` service calls: PAM session and login shell per call

**Code:** calls are run by the fork server (already in the user's session, no PAM, no shell for
services: `agent/qrexec-fork-server.c:40-61`) only if `qrexec_cmd_use_fork_server()` allows it
(`libqrexec/exec.c:477-482`) and a fork server for that user exists. Everything else (root, which
has no fork server; `nogui:`; services with `exit-on-*`/`skip-service-descriptor`; calls before the
GUI session is up) goes through `do_exec()` in `agent/qrexec-agent.c:154-350`: `pam_start("qrexec")`
(232), `pam_open_session` (253, includes `pam_systemd`), then the service runs through
`/bin/sh -lc` (`libqrexec/exec.c:176-213`, called with `use_shell=true` at qrexec-agent.c:313).

**Evidence.**
- real HW (openQA hw1, ms per qube-to-qube call, median of 10 jobs):

  | template | socket service | exec, user (fork server) | exec, root (PAM) |
  |---|---|---|---|
  | fedora-44-xfce | 15.6 | 20.0 | 76.3 |
  | debian-13-xfce | 15.7 | 19.4 | 37.2 |
  | whonix-gateway-18 | 16.3 | 23.0 | 62.3 |
  | whonix-workstation-18 | 18.7 | 21.9 | 65.8 |

- real HW journal timeline of one root call in this disposable (`qubes.VMRootExec+free`,
  `logs/journal-realhw.txt`): executed .2405; `user-0.slice` created and
  `user-runtime-dir@0.service` started .2500 (it was stopped 10 s after the previous call, so each
  isolated root call mounts and later unmounts `/run/user/0`); logind session (class
  `background-light`, so no `user@0.service`) .2518; `session-6.scope` .2724; session opened .2732
  (PAM open 32.7 ms, of which ~30 ms after `pam_selinux`, nearly all pam_systemd's CreateSession:
  slice, runtime dir, scope); service and login shell
  done .3166 (43.4 ms); exited .3181 (77.6 ms total).
- real HW microbenchmark (`scripts/shell-cost.py`, PAM-like environment): `sh -c true` 1.2 ms,
  `sh -lc true` 24.2 ms (30 runs). The biggest single step is Fedora's `/etc/profile` running
  `hostnamectl --transient` (D-Bus to systemd-hostnamed): 43 ms when hostnamed has exited after
  idling, 3 ms when it runs; the rest are ~15 small forks in `/etc/profile.d`.
- lab, dom0 to qube, interleaved, 15 per variant (`logs/lat-stock-1.txt`): socket service 40 ms,
  service via fork server 43 ms, plain command via fork server 46 ms, service via PAM as user
  (`nogui:`) 324 ms, as root 315 ms, `qvm-run -p --no-gui VM true` 174 ms.
- frequency, real HW: 8 PAM sessions in 8 days of uptime in this disposable (2 qubes.ResizeDisk,
  3 VMRootExec, 2 VMRootShell, 1 SetMonitorLayout before the GUI session). Root calls are more
  frequent in templates during updates (the dom0 updater runs root `qubes.VMShell` steps), at
  suspend/resume (`qubes.SuspendPreAll/PostAll` as root in every running qube, in parallel), in
  sys-usb (`qubes.USB` has `force-user='root'`), and with `qvm-run -u root` or Salt.

**Impact:** ~55 to 60 ms extra wall time per root call on Fedora 44 (~18 ms Debian 13, ~40 ms
Whonix 18), plus the start/stop of `user-runtime-dir@0` 10 s later. Low on a typical desktop
because such calls are rare; noticeable for scripts that issue many root calls.

**Fix:** none without changing behaviour, so no patch is proposed. QubesOS/qubes-issues#9693 (open)
proposes an on-demand fork server; these numbers can serve it. Options and what they change:
(a) a per-user (including root) fork server started on demand: removes PAM and the login shell from
each call, but services would no longer get a fresh logind session (scope/cgroup, loginuid/audit
session, `pam_limits`, `pam_env`) per call; (b) skipping `sh -l` only for internal root services
(`force-user='root'`): changes their environment (PATH, LANG from `/etc/profile`). In both cases dom0
is unchanged and root inside the qube runs the same commands, but the per-call session semantics
change, so this is the maintainers' decision.

## 4. tinyproxy relays update traffic 2 KiB at a time (sys-net)

**Code:** `qubes.UpdatesProxy` in sys-net is a `/dev/tcp/127.0.0.1/8082` symlink
(qubes-core-agent-linux `qubes-rpc/Makefile:104`): the agent connects to tinyproxy directly, no
process. tinyproxy 1.11.2 (Fedora 44) reads `READ_BUFFER_SIZE (1024 * 2)` per `read()`
(`src/buffer.c:211`) with a `malloc` per chunk, one chunk per `poll()` round (`src/reqs.c:1221-1283`).
tinyproxy master replaced this with a 64 KiB ring buffer (`BUFFER_CAPACITY`, commit 41e5b88c47 of
2026-07-30, "buffer: replace complex and line-centric linked-list impl"), after the latest release
1.11.3 (2026-03-07); Fedora 44 ships 1.11.2.

**Evidence (lab, `logs/tinyproxy-lab.txt`):** a private tinyproxy instance with the Qubes updates
config relaying 256 MiB from a local HTTP server: 131 072 `read` + 131 072 `poll` + 131 083
`sendto` = 393 276 syscalls (~1.57 million per GiB); 0.37 CPU-s per 256 MiB (~1.5 CPU-s/GiB in the
loaded lab); 306 MB/s through the proxy against 1.1 GB/s direct.

**Impact:** low: template updates are network-bound and infrequent (a few CPU-seconds in sys-net
per GiB of updates). **Fix:** ship the next tinyproxy release with the new buffer (or a distribution
backport); no Qubes code change. **Security:** inside the NetVM, which is untrusted anyway; no
Qubes boundary involved. (Whonix makes `qubes.UpdatesProxy` an executable wrapper, bash +
`try-wait-for-tor-service-running` + `socat` with its default 8 KiB buffer, per connection; that
costs tens of ms per connection, negligible next to Tor.)

**Upstream:** fixed in tinyproxy master (above); no Qubes issue found (search "tinyproxy
performance" in qubes-issues).

## 5. GUI app launches run qubes.WaitForSession twice

**Code:** menu entries run `qvm-run -q -a --service -- VM qubes.StartApp+NAME`
(qubes-desktop-linux-common `qubesappmenus/receive.py:270-271`). In GUI mode `qvm-run` first makes a
separate `qubes.WaitForSession` call (qubes-core-admin-client `qubesadmin/tools/qvm_run.py:435-446`).
`qubes.StartApp` (like OpenInVM, OpenURL, VMExecGUI, ...) has `wait-for-session=1`, so the agent
then forks and runs the `qubes.WaitForSession` script again before every such call, even with the
session long up (`agent/qrexec-agent.c:552-591, 631`). The script polls with `sleep 0.1`
(`qubes-rpc-base/qubes.WaitForSession:10-12`).

**Evidence:** real HW, the script with the session up: 8.5 ms median (20 runs). Lab (12
interleaved calls, `logs/lat-wfs-lab.txt`): the same trivial service 55 ms without and 105 ms with
`wait-for-session=1`. One extra qrexec call costs ~20 ms or more on real HW (openQA, above).

**Observation (not performance):** the agent runs the waiter as root without a session, so its
`systemctl --user --wait is-system-running` step cannot reach the user's manager; this disposable's
journal has three root `systemctl` errors "Failed to connect to user scope bus ...
$XDG_RUNTIME_DIR not defined" consistent with that (circumstantial: the agent does not log the
calls that go to the fork server). In practice the agent-side wait only waits for the fork-server
socket.

**Impact:** ~30 ms per app launch from the menu on real HW, out of a few hundred ms. **Fix
options:** in the agent, check that the fork-server socket accepts a connection instead of spawning
the script (keeps today's effective behaviour, see the observation); or in `qvm-run`, skip the
separate call for `--service` calls whose service waits itself (needs a way to know that; e.g. only
for `qubes.StartApp`). **Security:** qube-side agent code or a dom0 client tool's call sequence; no
dom0 validation or policy changes. **Upstream:** no issue found for the duplicate wait; related: QubesOS/qubes-issues#10443
(WaitForSession processes accumulating with preloaded disposables).

## Checked, no problem found

- **Policy evaluation:** ~1 ms per evaluation in the lab dom0 with 28 qubes (median 0.92 to 1.10
  ms, `just_evaluate`, `logs/policy-timing-lab.txt`); the `internal.GetSystemInfo` call it makes per
  request (`qrexec/tools/qrexec_policy_exec.py:361`, `qrexec/utils.py:151-176`) takes 0.89 ms and is
  cached in qubesd (`qubes/api/internal.py:111-171`); policy files are parsed once and reloaded by
  inotify (`qrexec/policy/utils.py:27-87`). The qubesd call is synchronous inside the asyncio daemon:
  while a qube was shut down and removed, evaluation p99 was 4 to 20 ms with one 106 ms outlier
  (`logs/coupling-lab.txt`). Minor.
- **qrexec-daemon:** one fork per request plus the policy socket; services in dom0 are executed
  without a login shell (`daemon/qrexec-daemon.c:1167-1179`).
- **qubes.UpdatesProxy and qubes.ConnectTCP targets:** `/dev/tcp` symlinks (`qubes-rpc/Makefile:
  103-104`, `libqrexec/exec.c:409-417, 892`): the agent connects TCP itself; no process, no PAM.
- **Fork server vs socket service:** +4 to 5 ms per call on real HW (openQA), the fork/exec of the
  service itself.
- **Time sync:** `qvm-sync-clock` every 6 h per qube (`vm-systemd/qubes-sync-time.timer:7`).
- **Clipboard:** GUI protocol, at most 256 kB; per paste one policy evaluation over the simple
  socket (~1 ms) and one dom0-local `qrexec-client` spawn (`gui-daemon/xside.c:1185-1215,
  1647-1700`); user-paced.
- **File copy per-file overhead:** 2000 files of 1 KiB in 20 directories in 35 ms on real HW
  (~17 µs per file, both ends); the per-component `O_NOFOLLOW` opens must stay and are cheap.
- **`syncfs()` at the end of an unpack** (`unpack.c:388`): once per transfer, needed because
  qvm-move deletes the source after success.

## Not verified

- End-to-end qube-to-qube copy gains (Findings 1 + 2) and the USB proxy buffer size: no lab path
  without policy changes; real-HW verification steps are given in Finding 2.
- The pam_systemd share of the PAM cost is inferred from one real-HW journal timeline; a
  controlled breakdown in the lab was not meaningful under the lab load.
- No end-to-end speed-up from any change in this report is claimed from the lab.

## Lab hygiene

Used `pb-qrx-1` (fedora-44-xfce, memory 400, maxmem 1500), removed at ~01:45 UTC; `pb-qrx-2`
failed to start under the lab load and was removed. No policy file, dom0 configuration or package
was changed; dom0 temporary files (sparse files, scripts) were removed. Inside `pb-qrx-1`'s
non-persistent root only: test services `/etc/qubes-rpc/test.*`, Fedora's own `strace` binary
extracted from its RPM on the AWS host (no dnf), the patched library bind-mounted for single tests,
and a tmpfs on `~/QubesIncoming` (no disk blocks written for the copies).
