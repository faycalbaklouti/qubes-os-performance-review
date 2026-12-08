# Adversarial Verification of `qrexec-io` (`gemini`)

Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/qrexec-io.md`
Reviewed artifacts: `/srv/qubes-lab/runs/perf-broad-20261208/qrexec-io/{filecopy-crc-buffer.diff,scripts/*,logs/*}`
Upstream trees checked: `/srv/qubes-lab/runs/perf-broad-20261208/src/` at commits in `notes/upstream-commits.txt` (`qubes-linux-utils` `caf6beb0f4a5`, `qubes-core-qrexec` `af105736920a`, `qubes-core-agent-linux` `573c5c057134`, `qubes-core-admin` `73933dd1f5c4`, `qubes-core-admin-client` `9bd168a0688e`, `qubes-core-admin-linux` `a2ff2c3b2864`, `qubes-desktop-linux-common` `992d022cd39b`, `qubes-app-linux-usb-proxy` `e15ab90f9afb`, `qubes-gui-agent-linux` `2ff799ab8542`, `qubes-vmm-xen` `e1daec47e5a6`).

## Summary Verdict Table

| # | Finding | Verdict | Key Reasons / Required Corrections |
|---|---------|---------|------------------------------------|
| 1 | File copy (`libqubes-rpc-filecopy.so.2`) computes CRC-32 byte-at-a-time (`crc32.c:50-101`) and does 4 KiB `read`/`write` I/O (`copy-file.c:12-38`) | **CONFIRMED-WITH-CORRECTIONS** | Code, wire-CRC equivalence (incl. empty, unaligned tails, and >4 GiB `size_t` / chained inputs), 64 KiB buffer size/quota safety, and dom0 setuid attack-surface neutrality all hold. **Corrections:** (a) `crc32_z(inCrc32, NULL, 0)` returns `0` when `inCrc32 != 0` whereas stock `Crc32_ComputeBuf` returns `inCrc32` — add `if (!bufLen) return inCrc32;` in the diff (mentioned in prose, omitted from `.diff`); (b) `.diff` includes an unmeasured `ioall.c:100` (`copy_fd_all`) hunk and omits `BuildRequires: pkgconfig(zlib)` in `rpm_spec/qubes-utils.spec.in` and `zlib` in `archlinux/PKGBUILD.in` (note: `debian/control:10` already has `libz-dev`), plus `make check` has no CRC/copy unit test; (c) `~3.6 CPU-s/GiB` real-HW saving reflects Fedora `zlib-ng-compat` (VPCLMULQDQ, ~10 GB/s); Debian 13 / Whonix 18 ship classic `zlib1g` (~3.5 GB/s, `~2.9–3.2 CPU-s/GiB` saved). |
| 2 | Bulk qube-initiated transfers (`qvm-copy`, file-manager copy, `qubes.USBAttach`) still use 64 KiB vchan buffers | **DOWNGRADED** | Source observation and grant-page count (`129` vs `33` pages) are accurate, and e2e speedup is honestly marked unverified. **Downgraded because:** (a) **none** of `qubes-core-agent-linux#706`, `qubes-core-qrexec#257` (fallback to 64 KiB), or `qubes-vmm-xen#224` is merged upstream (table line 153 falsely says `"done in #706"`, and current Qubes 4.3 has no `#257` retry); (b) Fedora 44 qubes use distro `xen-libs-4.21.2-6.fc44` (not `qubes-vmm-xen`), where `libxenvchan_server_init()` can `SIGSEGV` on `gntalloc` exhaustion before `#257` could retry; (c) `USBAttach` verification text omits the `limit >= 16384` gate needed in headless USB frontends (`limit = 1024`); (d) real-desktop `qvm-copy` wall-time gain will be capped below the ~3x / ~1 GB/s RAM projection by thin-LVM + LUKS `dm-crypt` + `blkback` + synchronous `syncfs()` (`unpack.c:388`). |
| 3 | Root and `nogui:` service calls run through PAM + `/bin/sh -lc` (`+55 to 60 ms` on Fedora 44) | **CONFIRMED-WITH-CORRECTIONS** | Exact code paths (`qrexec-agent.c:232,253,313`, `libqrexec/exec.c:176-213,477-481`), real-HW `disp4869` journal/microbenchmark (`77.6 ms`, `/etc/profile:48` `hostnamectl --transient`), and no-patch security rationale are confirmed. **Correction:** openQA `hw1` *is* bare-metal hardware (HP ProBook 445 G7, AMD Ryzen Fam17h), and the numbers match `VERSION=devel` (Qubes R4.4, Xen `4.22.0`), but `hw1` runs with `loglvl=all guest_loglvl=all com1=115200 sync_console`, and the 3 `VERSION=4.3` jobs in `205719..207962` (`205819, 206378, 207530`, Xen `4.19.6`) on the same `hw1` rig show an even larger root delta (`141.6 ms` vs `29.1 ms` = `+112.5 ms` on `fedora-44-xfce`). |
| 4 | `tinyproxy` in `sys-net` relays template update traffic 2 KiB per `read` (~1.57M syscalls/GiB) | **CONFIRMED** | `qubes-rpc/Makefile:104` (`/dev/tcp/127.0.0.1/8082`), `90-default.policy:78` (`target=sys-net`), Fedora 44 `tinyproxy-1.11.2` (`READ_BUFFER_SIZE = 2048` at `src/buffer.c:211`, still `2048` in `1.11.3`), syscall arithmetic (`393,276 * 4 = 1,573,104`/GiB), and low-impact assessment all check out. (Trivial note: upstream `master` uses a contiguous 64 KiB buffer compacted with `memmove`, not a ring buffer; `41e5b88c47` introduced it at 16 KiB before a follow-up bump to 64 KiB.) |
| 5 | GUI app launches run `qubes.WaitForSession` twice (`qvm_run.py:435-446` + `qrexec-agent.c:552-591,631`) | **CONFIRMED-WITH-CORRECTIONS** | Both code paths and the root `systemctl --user` failure are real (for normal AppVMs; `--dispvm` menu entries skip `qvm_run.py:435`). **Corrections:** (a) the `~30 ms` real-HW overhead is split across *both* waits (~20–27 ms `qvm-run` RPC call + ~8.5 ms agent local spawn), so neither `"or"` fix option alone saves ~30 ms (agent fast-path alone saves ~8.5 ms); (b) skipping `qvm-run`'s separate `WaitForSession` call for `qubes.StartApp` **regresses cold-boot readiness**: `qvm-run`'s call runs as `user` and genuinely waits for `systemctl --user --wait is-system-running`, whereas `qrexec-agent`'s internal `wait-for-session=1` runs as `root` where `systemctl --user` always fails (and on `main` `af10573`, probes `/run/user/0` instead of `cmd->username`!). |

**End-to-end speedup claim check (Special Attention 5):** **CLEAN.** No unsubstantiated end-to-end wall-time speedup is claimed anywhere in `notes/qrexec-io.md`. Lab `qvm-copy-to-vm` (`63 MB/s` vs `56–64 MB/s` in `logs/e2e-lab-1.txt`) is explicitly reported as unchanged due to the ~60 MB/s nested dom0-to-qube ceiling, Finding 1's real-HW gains are explicitly scoped to endpoint microbenchmarks (`fcbench`) and CPU-seconds, and Finding 2's ~3x / ~1 GB/s projection is explicitly labeled `"unverified end to end"` in the table, text, and `"Not verified"` section.

---

## Detailed Findings Verification

### 1. File copy: byte-at-a-time CRC-32 and 4 KiB I/O (`qubes-linux-utils` `caf6beb`)

- **Code & Reachability (`CONFIRMED`):**
  - `qrexec-lib/copy-file.c:12-38`: `char buf[4096];` (line 14), loop reads `min(4096, size - written)`, accumulates `*crc32 = Crc32_ComputeBuf(*crc32, buf, ret);` (line 30), and calls `write_all(outfd, buf, ret)` (line 31).
  - `qrexec-lib/crc32.c:50-101`: `Crc32_ComputeBuf()` runs a 1-byte-at-a-time Sarwate lookup (`crc32 = (crc32 >> 8) ^ crcTable[(crc32 ^ byteBuf[i]) & 0xFF];` at line 99) with pre- and post-inversion `^ 0xFFFFFFFF`.
  - Callers across all cloned repositories:
    - Qube sender/receiver (`qubes-core-agent-linux/qubes-rpc/`): `qfile-agent.c` (`do_fs_walk` -> `pack.c:171`), setuid-root `qfile-unpacker.c:305` (`do_unpack_ext` -> `unpack.c:232`), and `tar2qfile.c:810` (`copy_file_with_crc` -> `pack.c:148`, used by `qubes.Restore`/`qubes.RestoreById` during backup restore — an additional beneficiary not mentioned in the report).
    - Dom0 sender/receiver (`qubes-core-admin-linux/`): `file-copy-vm/qfile-dom0-agent.c:92` (`qvm-copy-to-vm`), and setuid-root (`04750 root:qubes`) `dom0-updates/qfile-dom0-unpacker.c:144` (called by `qubes.ReceiveUpdates` / `qubes-receive-updates:85`, `qvm-copy-from-vm:95`, and `qubesadmin/backup/restore.py:1065`).
  - Not fixed on `main` (`caf6beb`) or `release4.3`.

- **CRC-32 Bit-Identity Across All Inputs (`CONFIRMED`, with 1 `NULL`-pointer API edge case):**
  - **Algorithm & Test Vector:** Both `crc32.c` and zlib's `crc32_z()` implement reflected IEEE 802.3 CRC-32 (polynomial `0xEDB88320`, init `0xFFFFFFFF`, final XOR `0xFFFFFFFF`). Independent 1-core AWS verification against upstream `crc32.c` confirmed `"123456789"` -> `0xcbf43926` for both.
  - **Empty files, alignments, partial blocks, and `>4 GiB` files:**
    - For empty regular files (`filelen == 0`), `copy_file()` (`copy-file.c:18`, `while (written < size)`) executes 0 iterations; headers and filenames still pass through `write_all_with_crc` / `read_all_with_crc` with non-NULL buffers.
    - Tested all buffer alignments `0..31`, all tail lengths `0..520`, and 17 chunk-split steps (`1, 2, 3, 7, 15, 16, 17, 63, 64, 65, 511, 4095, 4096, 4097, 65535, 65536, 65537`) over `131,091` pseudo-random bytes: 100% bit-identical (`0xabc076e1`).
    - Tested a **`>4 GiB` stream (`4,295,045,073` bytes = `4 GiB + 77,777` bytes)** using a 1 MiB `memfd` tiled 4,100 times in virtual memory (`1 MiB` physical RAM):
      ```text
      zlib version: header=1.3 runtime=1.3
      vec 123456789: old=0xcbf43926 new=0xcbf43926 (expected 0xcbf43926)
      alignments 0..31, lengths 0..520, and 17 chunk-split sizes: ALL IDENTICAL (0xabc076e1)
      >4GiB (4295045073 bytes): old_4k=0xfd292825 new_64k=0xfd292825 new_single_crc32_z=0xfd292825
      ```
      Using `crc32_z(unsigned long, const Bytef *, z_size_t)` (available since zlib 1.2.9, 2016) rather than `crc32(..., uInt)` correctly handles both 64 KiB chaining across `>4 GiB` files and single-call `bufLen > UINT32_MAX`.
  - **API edge case (`buf == NULL`):**
    ```text
    empty (0, non-NULL, 0):        old=0x00000000 new=0x00000000
    empty (0, NULL, 0):            old=0x00000000 new=0x00000000
    empty (0xdeadbeef, non-NULL,0):old=0xdeadbeef new=0xdeadbeef
    empty (0xdeadbeef, NULL, 0):   old=0xdeadbeef new=0x00000000  <-- DIFFERS IF buf==NULL!
    ```
    In zlib, `buf == Z_NULL` returns initial CRC `0` regardless of `inCrc32` or `bufLen`. Stock `Crc32_ComputeBuf(0xdeadbeef, NULL, 0)` returns `0xdeadbeef`. No in-tree caller passes `NULL`, and the report noted `if (!bufLen) return inCrc32;` in prose under *Regression risk*, **but `filecopy-crc-buffer.diff` omitted it**. Because `Crc32_ComputeBuf` is exported in `<libqubes-rpc-filecopy.h>`, `if (!bufLen) return inCrc32;` should be included in the patch.

- **Mixed-Endpoint Fatal Detection (`CONFIRMED`):**
  - Neither RPM, Debian, nor Arch builds or ships `libqubes-rpc-filecopy.a`; all dom0 and qube binaries link dynamically to `libqubes-rpc-filecopy.so.2`.
  - In `pack.c:132-134` (`wait_for_result()`), the sender compares `hdr.crc32 != crc32_sum` and calls `call_error_handler("File transfer failed: checksum mismatch")` (`exit(1)`). Any CRC divergence between mixed stock/patched endpoints (dom0 <-> qube or Fedora <-> Debian/Whonix) is caught fatally at transfer completion (blocking `qvm-move` / `qvm-move-to-vm` source deletion and failing `qvm-copy`, `qvm-copy-from-vm`, `qubes-download-dom0-updates-finish.sh`, and `tar2qfile`). Note: by existing `qfile` protocol design, the unpacker writes files before returning `hdr.crc32`; the patch does not alter this.

- **64 KiB Buffer Validation, Quota & Stack Handling (`CONFIRMED`):**
  - `copy-file.c:19-22`: `(int)sizeof(buf)` is `65536` (no `int` overflow), and `count` never exceeds `size - written`, so `read(0, buf, count)` in `unpack.c` never consumes bytes belonging to the next `struct file_header`.
  - `unpack.c:223-232` (lines 475-484 in combined listing): `untrusted_hdr->filelen > LLONG_MAX` and `bytes_limit` (`EDQUOT`) are checked against the entire `untrusted_hdr->filelen` *before* `copy_file()` runs; larger `read`/`write` chunks cannot overshoot `bytes_limit`.
  - Stack depth: `do_fs_walk()` (`pack.c:205-239`) recurses per directory level, whereas `copy_file()` is only invoked for `S_ISREG` leaf files and returns before any recursive call, so only one 64 KiB buffer frame is ever live on the stack.

- **Packaging & Dom0 Setuid Attack Surface (`CONFIRMED-WITH-CORRECTIONS`):**
  - **Dom0 & qube setuid unpackers:** `qfile-dom0-unpacker` (`04750 root:qubes`) and `qfile-unpacker` (`04755 root:root`) load `libz.so.1` via `DT_NEEDED` before `chroot()`/`setuid()`. Direct inspection of `/usr/lib64/libz.so.1` on real Qubes 4.3 Fedora 44 hardware (`zlib-ng-compat-2.3.3`) and `/lib/x86_64-linux-gnu/libz.so.1` on Ubuntu 24.04 (`zlib 1.3`) via `nm -D` and `readelf -d` confirmed: zero `getenv`/`secure_getenv` imports, `NEEDED` is solely `libc.so.6`, and `INIT_ARRAYSZ` is 8 bytes (standard glibc `frame_dummy`). `crc32_z()` is invoked only inside `do_unpack_ext()` *after* `chroot()` and `setuid(uid)` over already-read, bounded buffers, with no decompression, parsing, or heap allocation. No security property or trust boundary changes.
  - **Patch & packaging hygiene (`filecopy-crc-buffer.diff`):**
    1. `filecopy-crc-buffer.diff` modifies `qrexec-lib/ioall.c:100` (`copy_fd_all()` `4096` -> `65536`), which `scripts/build-variants.sh` did not test and the report admits is unmeasured; drop from a minimal filecopy diff or test `qopen-in-vm`/`vm-file-editor` separately.
    2. `rpm_spec/qubes-utils.spec.in` needs `BuildRequires: pkgconfig(zlib)` (`pkgconfig(zlib)` is currently only in `qubes-kernel-vm-support.spec.in`), and `archlinux/PKGBUILD.in` needs `zlib` in `depends=()`. (`debian/control:10` already has `libz-dev` in `Build-Depends`, and `${shlibs:Depends}` handles runtime `zlib1g`.)
    3. `make -C qrexec-lib check` passes with `v-both`, **but** `validator-test` only tests `libqubes-pure.so.0` — there is no unit test for `Crc32_ComputeBuf` or `copy_file` in `qubes-linux-utils`.
  - **Arithmetic & Distro Variance:** Syscall counts (`1 GiB / 4096 * 2 = 524,288` ~ 525k/GiB; 64 MiB strace `32,851 -> 2,140` = 15.35x sender, `33,083 -> 2,502` = 13.22x receiver) and CPU savings (`(1.97 + 2.22) - (0.20 + 0.39) = 3.60 CPU-s/GiB`, ~14.4 CPU-s per 4 GiB) are arithmetically exact on Fedora (`zlib-ng-compat` VPCLMULQDQ at 10.2 GB/s). On Debian 13 / Whonix 18 (`zlib1g` 1.3.x without x86 PCLMULQDQ, ~3.5 GB/s, `~0.30 CPU-s/GiB`), combined endpoint CPU savings are slightly smaller (`~2.9–3.2 CPU-s/GiB`) though still a ~4–5x reduction.

---

### 2. Bulk qube-initiated transfers use 64 KiB vchan buffers (`DOWNGRADED`)

- **Code & Grant-Page Mechanics (`CONFIRMED`):**
  - `qrexec-client-vm --buffer-size` (`agent/qrexec-client-vm.c:102,122`) defaults to `VCHAN_BUFFER_SIZE = 65536` (`agent/qrexec-agent-data.c:50,224,365`); dom0 `qrexec-client` is hardcoded to `65536` (`daemon/qrexec-client.c:45,399`). Correctly leaves `qubes.ReceiveUpdates` (`dom0` maps qube grant pages — Invariant 1) and dom0-initiated calls untouched.
  - Grant-page cost: `1` control page + `2 * (65536 / 4096) = 33` pages (64 KiB) vs `1 + 2 * (262144 / 4096) = 129` pages (256 KiB, `+96` pages = `+384 KiB` per connection).
  - Xen hypervisor grant limit in Qubes 4.3 is `gnttab_max_frames=2048` (`qubes-vmm-xen/xen.spec.in:773`, >1M v1 grant entries per domain). Inside Linux qubes, `/sys/module/xen_gntalloc/parameters/limit` defaults to `1024` pages and is raised to `1073741824` by `qubes-gui-agent-pre.sh:31` (confirmed on `disp4869`).

- **Reasons for Downgrade:**
  1. **Relies on unmerged PRs misstated as in-place:** Table line 153 claims `qvm-connect-tcp | ... | done in #706`, and lines 36 & 168 rely on `#257 fallback` (`"#257 retries with 64 KiB if allocation still fails"`). Direct inspection of `qubes-core-agent-linux/network/qvm-connect-tcp:39`, `qubes-core-qrexec/agent/qrexec-agent-data.c:364-369`, and GitHub `.patch` feeds confirms **`qubes-core-agent-linux#706`, `qubes-core-qrexec#257`, and `qubes-vmm-xen#224` are all unmerged PRs** (opened 2026-12-07). On current Qubes 4.3, `qrexec-agent` exits with error 1 if the 256 KiB vchan allocation fails.
  2. **Distro `libxenvchan` crash path in Fedora 44 qubes:** On real Qubes 4.3 Fedora 44 (`disp4869`), `rpm -qf /usr/lib64/libxenvchan.so*` shows `xen-libs-4.21.2-6.fc44.x86_64` (Fedora's package, not `qubes-vmm-xen`). Even merging `qubes-vmm-xen#224` in Qubes will not patch Fedora's `xen-libs`, where `libxenvchan_server_init()` can `SIGSEGV` on uninitialized error cleanup if `gntalloc` allocation fails, defeating `#257`'s retry.
  3. **Headless `USBAttach` regression if ungated:** `qubes.USBAttach:12` runs in the USB frontend qube (potentially headless with `limit = 1024`, or early at boot before `qubes-gui-agent-pre.sh`). The report's verification instruction suggests adding `--buffer-size=262144` directly to `/etc/qubes-rpc/qubes.USBAttach` without repeating the `limit >= 16384` gate; in a headless USB frontend, 8 attached devices (`8 * 129 = 1032 > 1024`) would exhaust `xen_gntalloc`. Any `USBAttach` change must include the `limit >= 16384` gate.
  4. **Storage ceiling on real-desktop `qvm-copy`:** While raw vchan throughput scales `3.3x` (`2394 -> 7824 Mbit/s` = `299 -> 978 MB/s`) in RAM-to-RAM microbenchmarks, real desktop `qvm-copy` reads and writes through thin-LVM + LUKS `dm-crypt` + dom0 `blkback` on the same physical SSD/NVMe and waits for `syncfs()` (`unpack.c:388`) before completion, so real-world wall-time speedup on disk-backed files will be substantially lower than `~3x` / `~1 GB/s`.

---

### 3. Root and `nogui:` service calls: PAM session + login shell (`CONFIRMED-WITH-CORRECTIONS`)

- **Code & Real-HW Verification (`CONFIRMED`):**
  - All line citations in `qubes-core-qrexec` (`af10573`) are exact: `agent/qrexec-fork-server.c:40-55` (`exec_qubes_rpc2(..., false)`), `libqrexec/exec.c:477-481` (`qrexec_cmd_use_fork_server()`), `agent/qrexec-agent.c:232,253,313` (`pam_start("qrexec")`, `pam_open_session`, `exec_qubes_rpc2(..., true)`), and `libqrexec/exec.c:176-213` (`/bin/sh -lc`).
  - Verified on real Qubes 4.3 hardware (`disp4869`): `/etc/pam.d/qrexec` runs `pam_selinux`, `pam_loginuid`, and `system-auth`/`postlogin` (`pam_systemd`), and Fedora 44's `/etc/profile:48` invokes `/usr/bin/hostnamectl --transient`. The `disp4869` journal trace (`77.6 ms` total: `32.7 ms` PAM open + `43.4 ms` login shell + service) and `shell-cost.py` (`24.2 ms` `sh -lc true` vs `1.2 ms` `sh -c true`) are internally consistent.

- **openQA `hw1` Check (Special Attention 3 — `CORRECTION` on version & Xen debug flags):**
  - Queried `https://openqa.qubes-os.org/api/v1/jobs` and `serial0.txt` for jobs `205719..207962`:
    - **Real hardware confirmed:** `MACHINE=hw1` (`worker_id=49`, `WORKER_CLASS=hw1`) is a bare-metal **HP ProBook 445 G7** (`AMD Fam17h` Ryzen 4000 Renoir, ~8 GiB RAM), running 500 VM-to-VM iterations per test (`qubes-core-admin/tests/qrexec_perf.py:120`).
    - **Version & cmdline nuance:** As noted in the report's tier header (`"10 devel jobs"`), the cited medians (`15.6 / 20.0 / 76.3 ms` Fedora 44; `15.7 / 19.4 / 37.2 ms` Debian 13; `16.3 / 23.0 / 62.3 ms` Whonix-GW 18; `18.7 / 21.9 / 65.8 ms` Whonix-WS 18) come from `VERSION=devel` (**Qubes R4.4 devel**, Xen `4.22.0`, dom0 Linux `6.18.66-1.qubes.32.fc41`, Nov 22 – Dec 6, 2026; across all 13 passed `devel` jobs in that range we recomputed `15.6 / 19.8 / 76.5 ms` for Fedora 44, matching within `0.2 ms`). Two caveats apply to openQA `hw1`:
      1. `hw1` boots Xen with `loglvl=all guest_loglvl=all com1=115200,8n1,pci,msi,04:00.0 noreboot sync_console`, which adds synchronous 115200-baud UART latency when audit/systemd messages hit the console.
      2. The 3 passed **`VERSION=4.3`** jobs in the same ID range on the same `hw1` rig (`205819, 206378, 207530`, Xen `4.19.6`, Nov 23 – Dec 3, 2026) show an even larger root-call overhead (`fedora-44-xfce`: `17.5 ms` socket, `29.1 ms` user exec, `141.6 ms` root exec = `+112.5 ms`; `debian-13-xfce`: `17.6 / 26.2 / 55.1 ms` = `+28.9 ms`).
    - Because the `+55 to 60 ms` figure is independently reproduced on `disp4869` (real Qubes 4.3 hardware without `sync_console`), the report's estimate is conservative rather than inflated.

---

### 4. `tinyproxy` 2 KiB buffer in `sys-net` (`CONFIRMED`)

- `qubes-core-agent-linux/qubes-rpc/Makefile:104` symlinks `qubes.UpdatesProxy` -> `/dev/tcp/127.0.0.1/8082`; `qubes-core-admin/qubes-rpc-policy/90-default.policy:78` targets `sys-net` for `@type:TemplateVM`.
- `disp4869` ships `tinyproxy-1.11.2-8.fc44.x86_64`. Upstream `tinyproxy` `1.11.2` and `1.11.3` (`src/buffer.c:211`) use `#define READ_BUFFER_SIZE (1024 * 2)` with per-chunk `safemalloc`. Lab strace counts (`131,072 read + 131,072 poll + 131,083 sendto = 393,276` for 256 MiB = `1,573,104` syscalls/GiB) are exact.
- Trivial wording note: upstream commit `41e5b88c47` (2026-07-30) replaced the linked list with a contiguous linear buffer (`memmove` compaction, not a ring buffer) at `16 KiB` (`BUFFER_CAPACITY (16 * 1024)`), which a later commit on `tinyproxy` `master` bumped to `64 * 1024`. Low impact and NetVM-internal security assessment are completely sound.

---

### 5. GUI app launches run `qubes.WaitForSession` twice (`CONFIRMED-WITH-CORRECTIONS`)

- **Code Verification (Special Attention 4 — `CONFIRMED` for non-DispVM GUI app launches):**
  - `qubes-desktop-linux-common/qubesappmenus/receive.py:270-271`: regular AppVM `.desktop` entries run `qvm-run -q -a --service -- %VMNAME% qubes.StartApp+NAME`. (Note: DispVM entries at `receive.py:273-274` pass `--dispvm=%VMNAME%`, which `qvm_run.py:432` excludes via `if not args.dispvm`, so DispVM menu launches only wait once, inside `qrexec-agent`.)
  - `qubes-core-admin-client/qubesadmin/tools/qvm_run.py:384-385, 432-446`: in GUI mode (`args.gui` defaults to `has_gui(vm)`), `qvm-run` runs a full `vm.run_service("qubes.WaitForSession")` call before `run_command_single(args, vm)`. Because `qubes.WaitForSession` has no `rpc-config` override, `qrexec-agent` runs it as `user` (via fork-server when up, or via PAM when booting), where `XDG_RUNTIME_DIR=/run/user/1000` is defined and `systemctl --user --wait is-system-running` succeeds. (Side note: `qvm_run.py:441` pipes `vm.default_user` to stdin, which `qubes.WaitForSession` never reads.)
  - `qubes-core-qrexec/agent/qrexec-agent.c:552-592, 631` and `libqrexec/exec.c:931-949`: `qubes.StartApp.config` sets `wait-for-session=1`. On every `qubes.StartApp` request, `qrexec-agent` unconditionally forks and `execl()`s `/etc/qubes-rpc/qubes.WaitForSession` **as `root` (UID 0)** without checking whether `/var/run/qubes/qrexec-server.<user>.sock` is already up.
  - Confirmed on `disp4869` (`qrexec 4.3.15`): `/etc/qubes-rpc/qubes.WaitForSession` runs `systemctl --user --wait --quiet is-system-running`, which fails as root because `$XDG_RUNTIME_DIR` is unset (and on `qubes-core-qrexec` `main` `af10573`, `qubes-rpc-base/qubes.WaitForSession:15` sets `XDG_RUNTIME_DIR=/run/user/$(id -u)` = `/run/user/0`, targeting root rather than `cmd->username` and failing twice!).

- **Corrections on Impact Attribution & Fix Regressions:**
  1. **Each proposed `"or"` fix only removes part of the `~30 ms`:** The `~30 ms` real-HW cost is the sum of `qvm-run`'s extra qrexec call (~20–27 ms) *plus* `qrexec-agent`'s redundant local `WaitForSession` fork/exec (~8.5 ms).
     - Implementing **only** the agent fast-path (if `/var/run/qubes/qrexec-server.<user>.sock` already accepts a connection, skip spawning `qubes.WaitForSession`; otherwise fall back to spawning `qubes.WaitForSession` so cold-booting qubes and `gui=False` qubes without a fork server do not hang) preserves today's effective behavior and is safe, **but saves only ~8.5 ms** (not ~30 ms) unless `qvm-run` is also changed.
  2. **Skipping `qvm-run`'s `WaitForSession` call regresses cold-boot `systemd --user` readiness:** Because `qrexec-agent`'s internal `wait-for-session=1` runs `qubes.WaitForSession` as `root` (where `systemctl --user` fails), `qvm-run`'s separate `qubes.WaitForSession` call is currently the **only** place that actually waits for `systemctl --user --wait is-system-running` when autostarting an AppVM (`qvm-run -a`). Skipping `qvm-run`'s call for `qubes.StartApp` without first fixing `qrexec-agent` to query `cmd->username`'s user manager would drop the `systemd --user` readiness wait on cold boot.

---

### "Checked, no problem found" Spot-Checks (`CONFIRMED`)

- `qrexec/tools/qrexec_policy_exec.py:361` (`utils.get_system_info()`), `daemon/qrexec-daemon.c:1167-1179` (no login shell in dom0 `do_exec`), `qubes-rpc/Makefile:103-104` (`/dev/tcp` symlinks), `vm-systemd/qubes-sync-time.timer:7` (`OnUnitActiveSec=6h`), and `qrexec-lib/unpack.c:388` (`syncfs(cwd_fd)` once per transfer) all match upstream source and `logs/policy-timing-lab.txt` (`0.89–1.10 ms` median).
