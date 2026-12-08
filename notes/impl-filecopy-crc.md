# impl-filecopy-crc: faster file-copy checksum and bigger copy buffer (qubes-linux-utils)

Implementation of finding 1 of `notes/qrexec-io.md`, with the binding corrections of
`notes/verify-qrexec-io-fable.md`, `notes/verify-qrexec-io-gemini.md`, the coordinator, and the
two reviews of this implementation: `notes/verify-impl-filecopy-crc-gemini.md` (Gemini) and
`notes/verify-impl-filecopy-crc-fable.md` (Fable). Everything is under
`aws:/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc/` (scripts at the top level, raw
outputs in `logs/`, index in `logs/README.md`). Nothing was pushed, no PR or issue was opened.

**Decision (2026-12-08, coordinator, following both reviews): the deliverable is slicing-by-4
plus the 64 KiB buffer. Slicing-by-8 is rejected** under the brief's invariant "nothing that
creates a new timing channel between qubes" (section 6). It is kept only as a documented
alternative.

## In one paragraph

Every file copied between qubes (qvm-copy, qvm-move, qvm-copy-to-vm, dom0 updates, backup
restore through tar2qfile) goes through a checksum computed one byte at a time and through a
4 KiB copy buffer. The two commits compute the same checksum four bytes per step with an
in-tree, portable C loop (no zlib) and copy 64 KiB per system call. On the user's real hardware,
with **both ends patched**, the library code that the sending and receiving programs run uses
about 1.0 CPU-second per GiB on each side instead of about 2.2 (sending) and 2.4 (receiving): a
saving of about 2.6 CPU-seconds per GiB copied, counting both ends. A patched receiver behind an
unpatched sender saves less (about 1.4 CPU-s/GiB left). These CPU figures come from the library's
own packer and unpacker in two processes, **not from real qrexec** (the live lab run through
qrexec checked correctness only), and the change is **not shown to make copies finish sooner**. Like today's loop, every table lookup mixes the data with
the running checksum, so the cache lines used do not follow the data alone; the faster
slicing-by-8 variant does not have that property and was rejected.

## 1. Deliverables

| item | value |
|---|---|
| repository | qubes-linux-utils, base `caf6beb` (upstream `main`; still the tip on 2026-12-08) |
| **primary branch** | `perf/filecopy-crc` in `impl/filecopy-crc/qubes-linux-utils` |
| commit 1 | `0a71422` qrexec-lib: compute the file copy CRC-32 four bytes at a time |
| commit 2 | `44ef406` qrexec-lib: copy file data in 64 KiB chunks |
| **primary patches** | `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-0001-qrexec-lib-compute-the-file-copy-CRC-32-four-bytes-a.patch`, `patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-0002-qrexec-lib-copy-file-data-in-64-KiB-chunks.patch` (sha256 in `logs/exports.txt`) |
| release4.3 | the primary patches apply with `git am` to `release4.3` (`252cbdb`, 4.3.20) unchanged; `qrexec-lib/` is identical on both branches; branch `perf/filecopy-crc-release4.3` = `eeb623b`, `ca6d3c1`; `make check` with ASan+UBSan passes there (`logs/s4-release43.txt`) |
| rejected alternative | branch `perf/filecopy-crc-slice8-rejected` (`b441e14`, `acc5175`), patches `filecopy-crc-REJECTED-slice8-000{1,2}-*.patch` |
| reviewed states | tags `reviewed-slice4` (`411fdc3`), `reviewed-slice8` (`f83ee6f`), `reviewed-slice8-release4.3` (`105dde7`) |
| commit hygiene | author faycalbaklouti, `GIT_MASTER=1`, trailer `Co-authored-by: sisyphus-dev-ai`, no Signed-off-by, upstream-style subjects, reference `QubesOS/qubes-issues#5866` |
| packaging | no change needed: no new dependency (same `NEEDED`, same 27 exported symbols, `logs/s4-abi-check.txt`); the test needs only libc and runs in the existing `make check` (GitLab CI and the RPM `%check`; the Debian build does not run `make check`) |

**What changed since the reviews (all re-tested, section 4):** the old names are gone
(`perf/filecopy-crc` now holds slicing-by-4; slicing-by-8 moved to `...-slice8-rejected`; the old
`perf/filecopy-crc-slice4` and the slicing-by-8 release4.3 branch were deleted, their reviewed
states are tagged). In `crc32.c` only a comment was added (the reasons not to slice wider); the
benchmark build of the primary has byte-identical `.text` and `.rodata` to the reviewed
`981cd5c`/`411fdc3` build (`logs/build-s4-libs.txt`). The commit messages were rewritten: the
buffer commit no longer quotes the slicing-by-8 figure (0.7 CPU-s/GiB) and now uses measured
slicing-by-4 numbers with the both-ends condition; the unsupported sentence "a copy between
qubes is still limited by the qrexec data channel" (in both checksum commits) is gone, and all
four commits (primary and rejected) now say "this is not shown to make copies between qubes
finish sooner".

## 2. Commit 1: slicing-by-4 CRC-32 (`qrexec-lib/crc32.c`)

- The 256-entry table (upstream `crc32.c:53-89`) becomes `static const uint32_t crcTable[4][256]`.
  Table 0 is the old table, byte for byte (`gen-crc32.py` asserts it); table k is the register
  update for a byte followed by k zero bytes. All 1 024 constants were regenerated independently
  by Gemini (exact match).
- Main loop, 4 bytes per step: `c = T3[(c ^ p[0]) & 0xFF] ^ T2[((c >> 8) ^ p[1]) & 0xFF] ^
  T1[((c >> 16) ^ p[2]) & 0xFF] ^ T0[(c >> 24) ^ p[3]]`. **Every index is a byte of the CRC
  register XORed with a data byte**, as in the old loop. Only single-byte loads: no endianness
  dependence, no unaligned access, no type punning. A code comment says not to slice wider and
  why.
- The last 0-3 bytes go through the old byte loop. If the previous value does not fit in 32 bits
  (only possible with a 64-bit `unsigned long`; no caller does it), the whole buffer goes through
  the old byte loop, so even that case returns exactly the old result.
- Zero length: no loop runs and the pointer is never used, so `Crc32_ComputeBuf(x, NULL, 0)`
  returns `x` for every `x` (the coordinator's and Gemini's requirement).
- Same signature, symbols and `NEEDED` entries. Size against upstream: `.text` +128 bytes,
  `.rodata` +2048 bytes (`logs/s4-abi-check.txt`; the rejected slicing-by-8 adds 176 and 6144;
  the earlier report's ".text +6.3 KiB" was wrong, as Fable noted).

## 3. Commit 2: 64 KiB copy buffer (`qrexec-lib/copy-file.c`)

`char buf[4096];` becomes `char buf[65536];` (upstream `copy-file.c:14`), nothing else.
`copy_file()` still asks `read()` for `min(sizeof buf, size - written)` bytes, so it never reads
past a file's data (the next header stays in the stream). The unpacker's name, path, size and
quota checks (`unpack.c:198-231`) run before the call and are unchanged. The unmeasured `ioall.c`
change of the prototype is dropped. Progress callbacks come every 64 KiB instead of 4 KiB;
`qfile-agent` acts on them only every 15 MB.

## 4. Tests (primary series, final hashes `0a71422`/`44ef406`)

### 4.1 What `qrexec-lib/filecopy-test.c` checks (run by `make check`)

Checksum (commit 1), against a bit-at-a-time CRC-32 written on `unsigned long` like the old
function (so it also defines the old result for values wider than 32 bits): check value
`"123456789"` = `0xCBF43926`; zero length with `NULL` and with a real buffer for 8 previous values
including `0x100000000`, `0xFFFFFFFF00000000` and `ULONG_MAX`; every byte value at every position
of a step from a zero register (so every table entry is used); every length 0..4200 at every
alignment 0..64; exact-size heap buffers of 1..300 bytes (ASan sees any over-read); 200 previous
values wider than 32 bits with lengths up to 4096; 32 random buffers up to 1 MiB in random pieces
(empty ones included); a chained 3 MiB run in 4096, 65536, 65533 and 1-byte pieces and in one call.

`copy_file()` (commit 2): a 3 x 65536 + 1000 byte memfd followed by a 100-byte "next header" must
be copied exactly, with the reference CRC, the input offset ending exactly at the file size, and
**in 4 chunks of 65536, 65536, 65536 and 1000 bytes** (seen through the library's progress
callback); an empty file makes no `read()` and leaves the CRC alone; `crc32 == NULL` works; data
ending early gives `COPY_FILE_READ_EOF`; a socket stream written in pieces of 1 to 100000 bytes is
copied exactly and the trailer stays in the socket.

### 4.2 Pre-fix failing, post-fix passing (AWS host, gcc 13.3.0 / clang 18.1.3, `-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all`)

`logs/s4-tests-summary.txt` (`run-tests-s4.sh`; every state built from `git archive`):

```
# 2026-12-08T03:29:48Z primary branch perf/filecopy-crc: 0a71422 44ef406 on caf6beb
upstream                 gcc    san   filecopy-test BUG: copy_file() copied 197608 bytes in 49 chunks, the first of 4096 bytes; expected 4 chunks: 3 of 65536 bytes and 1 of 1000 bytes exit status: 134
upstream-crctest         gcc    san   filecopy-test exit status: 0
commit1                  gcc    san   filecopy-test exit status: 0
commit1-fulltest         gcc    san   filecopy-test BUG: copy_file() copied 197608 bytes in 49 chunks, the first of 4096 bytes; expected 4 chunks: 3 of 65536 bytes and 1 of 1000 bytes exit status: 134
final                    gcc    san   filecopy-test exit status: 0
final                    clang  san   filecopy-test exit status: 0
upstream                 clang  san   filecopy-test BUG: copy_file() copied 197608 bytes in 49 chunks, the first of 4096 bytes; expected 4 chunks: 3 of 65536 bytes and 1 of 1000 bytes exit status: 134
final                    gcc    plain check         exit status: 0
final                    gcc    san   check         exit status: 0
```

- **Why it fails on upstream:** only because of the new 64 KiB chunk assertion. That is a pin on
  a performance property, not a bug that upstream has (Fable 3.1); a PR text must say so. The
  checksum tests pass on upstream by design (`upstream-crctest`): the function's results must not
  change, so commit 1 cannot have a failing-before test; mutants (4.3) show the tests have teeth.
- `make check` (existing `validator-test` + `filecopy-test`) passes plain, with sanitizers, on
  `release4.3`, and with the GitLab CI flags (`logs/s4-ci-coverage-check.txt`: lines executed
  `crc32.c` 100% of 18, `copy-file.c` 76.92% of 26; the 6 unexecuted lines are the read/write
  error returns and `copy_file_status_to_str()`, untouched by the patch).
- The clang run adds `-Wno-unused-command-line-argument` (the upstream Makefile passes `-pie`
  when compiling; a build-flag diagnostic) and `-shared-libsan`.
- ILP32: `crc32.c` compiles with `gcc -m32 -O2 -Wall -Wextra -Werror` (compile only).
  **Big-endian: not tested** (no toolchain); by reading, only single-byte loads and shifts of
  values, so no endian dependence (Fable agrees, also unverified).

### 4.3 Mutants: 7 of 7 caught (`logs/s4-mutant-*.diff`)

```
mut-table-entry          BUG: byte value: CRC 0xfd3e7419, expected 0xfd3e7409 (previous value 0xffffffff, 8 bytes)
mut-swapped-tables       BUG: check value: CRC 0xad459fb7, expected 0xcbf43926 (previous value 0x0, 9 bytes)
mut-no-32bit-guard       BUG: NULL buffer: CRC 0x0, expected 0x100000000 (previous value 0x100000000, 0 bytes)
mut-nonempty-truncation  BUG: previous value wider than 32 bits: CRC 0x60cd8ae7, expected 0x6879d694 (previous value 0xd4b47371a792183b, 2259 bytes)
mut-null-returns-0       BUG: NULL buffer: CRC 0x0, expected 0x1 (previous value 0x1, 0 bytes)
mut-tail-off-by-one      BUG: check value: CRC 0x9ae0daaf, expected 0xcbf43926 (previous value 0x0, 9 bytes)
mut-unbounded-read       Assertion `lseek(infd, 0, SEEK_CUR) == (off_t)size' failed.
```
(one bit of table 3 entry 99; tables 1 and 2 swapped; 32-bit guard replaced by `if (1)`;
**Gemini's non-empty truncation mutant**, guard replaced by `if (bufLen >= 4)`, which only the
wide-value data test can catch, and does; zlib-style `NULL` handling; last tail byte skipped;
`copy_file()` reading a full buffer near the end.) Fable ran 8 more mutants on both variants
(wrong top bit of the last table entry, unmasked index, wrong shift, CRC over the requested
instead of the read size, 128 KiB buffer, one byte too many, CRC of the tail skipped, wide value
kept high); all were caught (`notes/verify-impl-filecopy-crc-fable.md` 3.2).

### 4.4 Old and new library side by side

| where | old | new | cases | long run |
|---|---|---|---|---|
| real HW (`logs/realhw-s4-bench.txt`) | **installed Fedora `qubes-utils-libs-4.3.19-1.fc44`** | primary build | 296 337, **0 mismatches** | 64 MiB + 77 777 bytes, old fed 4 KiB pieces, new 64 KiB pieces: equal after every MiB |
| AWS (`logs/alt-slice4-aws.txt`) | upstream `main` build | same code as the primary | 296 337, **0 mismatches** | 4 GiB + 77 777 bytes: equal after every MiB (`0x6f87b5d7`) |
| Fable (own `vdiff.c`, ASan+UBSan) | upstream, slicing-by-8, slicing-by-4, bitwise reference, zlib 1.3 | | 239 487, 0 mismatches, incl. every table entry alone (with linearity a proof for all 32-bit inputs) | 192 MiB chained, equal to zlib |
| Gemini (own `spot.c`) | upstream, slicing-by-4, slicing-by-8 | | buffers against a `PROT_NONE` guard page, `NULL`/`PROT_NONE` with length 0, patterns, wide-value split chains: all equal | |

## 5. Measurements

Evidence tiers: **real HW** = the disposable qube `disp4869` on the user's machine (Intel Core
Ultra 7 270K Plus, Fedora 44, 4 vCPUs, other sessions running); **AWS** = the lab's AWS host
(Xeon 6975P-C, KVM guest, not nested, heavily shared); **lab** = nested Qubes, pass/fail only.
"Endpoints" = the library's real packer (`qfile_pack_init`, `do_fs_walk`,
`notify_end_and_wait_for_result`) and unpacker (`do_unpack_ext`) in two processes joined by two
socketpairs like a qrexec service (`fcpair.c`), each process with its own library; CPU = user +
system time per process. **Nobody measured through real qrexec**; through qrexec the receiver
reads whatever the qrexec agent delivers. Harness wall-clock rates are noise and not claimed.

### 5.1 Real hardware, endpoints, slicing-by-4 series

Mine (`logs/realhw-s4-bench.txt`, 03:26Z, 128 MiB random file on ext4, 15.6 CPU-s in total, files
deleted; same library on both ends unless noted):

| library | sender CPU-s/GiB | receiver CPU-s/GiB |
|---|---|---|
| installed `qubes-utils-libs-4.3.19` (Fedora build), 6 rounds | 2.15 - 2.41 (2.15 - 2.18 in the undisturbed 2nd repetition) | 2.40 - 2.65 (2.40 - 2.42) |
| upstream `main` rebuilt like the patched builds | 2.15 - 2.19 | 2.34 - 2.47 |
| commit 1 only (slicing-by-4, 4 KiB buffer) | 1.18 - 1.19 | 1.36 - 1.38 |
| **both commits, both ends** | **1.01 - 1.05** | **0.95 - 0.99** |
| installed sender, patched receiver | 2.17 - 2.29 | **1.36 - 1.43** |
| patched sender, installed receiver | 1.05 - 1.07 | 2.33 - 2.34 |

Fable's independent run (same harness, `verify-fable-filecopy-crc/realhw-s4.txt`, 6 rounds each):
upstream 2.12-2.16 / 2.34-2.42; **slicing-by-4 + 64 KiB 0.96-0.99 / 0.96-1.02**; slicing-by-8 +
64 KiB 0.67-0.73 / 0.68-0.75.

So, with both ends patched: **about 2.6 CPU-seconds less per GiB copied, counting both ends**
(Fable: 4.5 today, 2.0 with slicing-by-4, 1.4 with slicing-by-8), i.e. about 10 CPU-seconds for
a 4 GiB file, split between the two qubes (or a qube and dom0). Slicing-by-4 gets about 80% of
the saving of slicing-by-8 (Fable 82% on real HW, Gemini 79-81%); slicing-by-8 would save about
0.55 CPU-s/GiB more. **The receiver figure needs a patched sender**: behind an unpatched sender
the receiver gets 4 KiB pieces and needs about 1.4 CPU-s/GiB (slicing-by-8 behind an unpatched
sender: 1.16-1.21, `logs/realhw-bench.txt`). The negative control (receiver CRC off by one bit)
made the installed sender stop with "File transfer failed: checksum mismatch" (sender exit 1).

### 5.2 AWS host, endpoints (`logs/alt-slice4-aws.txt`, 1 GiB random file in /dev/shm, 4 rounds each, interleaved)

| library on both ends | sender CPU-s/GiB | receiver CPU-s/GiB |
|---|---|---|
| upstream `main` | 2.78 - 2.81 | 2.86 - 2.88 |
| **slicing-by-4 + 64 KiB (primary)** | **1.25 - 1.27** | **1.27 - 1.31** |
| slicing-by-8 + 64 KiB (rejected) | 0.83 - 0.89 | 0.87 - 0.91 |

Mixed: upstream sender with primary receiver, receiver 2.0; primary sender with upstream
receiver, sender 1.30. Savings both ends: 3.11 (primary) against 3.93 (rejected) CPU-s/GiB.

### 5.3 Checksum alone

| variant (64 KiB pieces unless noted) | real HW | AWS |
|---|---|---|
| byte loop (today) | 665 - 692 MB/s, 1.55 - 1.62 CPU-s/GiB | 470 - 475 MB/s, 2.26 - 2.29 |
| **slicing-by-4 (primary)** | **1669 - 1693 MB/s, 0.63 - 0.64** (library build against the installed library: x2.4) | 1153 - 1167 MB/s, 0.92 - 0.93 (x2.5) |
| slicing-by-8 (rejected) | 3095 - 3101 MB/s, 0.35 | 2255 - 2261 MB/s, 0.48 |
| slicing-by-16 (not proposed) | 5802 - 5998 MB/s, 0.18 | 4235 - 4332 MB/s, 0.25 |
| system zlib `crc32_z` (rejected: dependency in dom0 and setuid code) | zlib-ng 2.3.3: 34 - 35 GB/s, 0.03 | zlib 1.3: 5.1 GB/s, 0.21 |

Sources: `logs/realhw-s4-bench.txt` (library builds, old fed 4 KiB pieces), `logs/crcvariants-{realhw,aws}.txt`
(standalone loops), `logs/alt-slice4-aws.txt`. On the zlib point raised by the coordinator:
Debian and Whonix templates ship classic zlib, which on the AWS CPU is about 2.3x slicing-by-8
and 4.4x slicing-by-4, while Fedora's zlib-ng is about 11x slicing-by-8 on the real-HW CPU
(different CPUs, an indication only); a zlib patch would have helped Fedora qubes far more than
Debian/Whonix ones and added a dependency in front of untrusted data in dom0 and the setuid
unpacker. The in-tree loop gives the same gain everywhere.

### 5.4 Lab, live qrexec with the primary library (`logs/live-lab-s4.txt`, throwaway qube `pb-filecopy-crc-2`, removed)

dom0: `qubes-utils-libs-4.3.19-1.fc41`, `qubes-core-dom0-linux-4.3.26`, `qubes-core-qrexec-4.3.15`.
Qube: fedora-44-xfce, `qubes-utils-libs-4.3.19-1.fc44`, `qubes-core-agent-4.3.48`, SELinux enforcing,
no netvm; 16 MiB random data on tmpfs at both ends. Primary build sha256 `f264e40d...`, negative
control (same code, CRC off by one bit) `a324a316...`. Lab package freshness (latest +
security-testing) was **not** re-checked.

```
## A: dom0 stock sender (qvm-copy-to-vm) -> qube receiver (setuid qfile-unpacker)
receiver=stock    qvm-copy-to-vm exit 0, lib e9ed46ba02597baa, received dd8c6ce07c572708, 0.9 s; sender stderr:
receiver=s4both   qvm-copy-to-vm exit 0, lib f264e40d9e1cad78, received dd8c6ce07c572708, 1.0 s; sender stderr:
receiver=s4badcrc qvm-copy-to-vm exit 1, lib a324a3168abdc3d2, received dd8c6ce07c572708, 0.7 s; sender stderr: File transfer failed: checksum mismatch
receiver=s4both   qvm-copy-to-vm exit 0, lib f264e40d9e1cad78, received dd8c6ce07c572708, 0.5 s; sender stderr:
## B: qube sender (qfile-agent) -> dom0 stock receiver (qfile-dom0-unpacker)
sender=stock    qfile-agent (via qvm-run) exit 0, dom0 qfile-dom0-unpacker exit 0, received 70438034aff87787, 0.6 s; sender stderr:
sender=s4both   qfile-agent (via qvm-run) exit 0, dom0 qfile-dom0-unpacker exit 0, received 70438034aff87787, 0.4 s; sender stderr:
sender=s4badcrc qfile-agent (via qvm-run) exit 1, dom0 qfile-dom0-unpacker exit 0, received 70438034aff87787, 0.7 s; sender stderr: qfile-agent: Fatal error: File transfer failed: checksum mismatch (error type: Success)
sender=s4both   qfile-agent (via qvm-run) exit 0, dom0 qfile-dom0-unpacker exit 0, received 70438034aff87787, 0.9 s; sender stderr:
```
(source sha256 prefixes: dom0 `dd8c6ce07c572708`, qube `70438034aff87787`.) In A the library is
swapped with a bind mount over `/usr/lib64/libqubes-rpc-filecopy.so.2` (the setuid unpacker ignores
`LD_LIBRARY_PATH`); in B `qfile-agent` gets it through `LD_LIBRARY_PATH` and the dom0 unpacker is
driven like `qvm-copy-to-vm` drives its agent (named pipe + `qvm-run -p`, so the transport is
qubes.VMShell, not the qubes.Filecopy or qubes.ReceiveUpdates service). Times are lab-only.
Lab state: dom0 responsive (load 0.7); other sessions had 1-3 throwaway qubes up; the lab qcow2
grew 367 MiB during the 5-minute window, mostly from other sessions' qubes (not attributable;
`logs/live-lab-s4-qcow2.txt`). The rejected slicing-by-8 build passed the same test earlier
(`logs/live-lab.txt`).

## 6. Security

### 6.1 Cache side channel: why slicing-by-8 was rejected (analysis and model, no attack tried)

Evidence tier for this whole section: **source reading, the disassembly of the built libraries
and standalone models. No Prime+Probe or other attack was tried by anyone.** It summarises
section 1 of Fable's review and section 1 of Gemini's review; my own first model is
`logs/footprint-model.txt`.

| | today (byte loop) | slicing-by-4 (primary) | slicing-by-8 (rejected) |
|---|---|---|---|
| tables | 1 x 256 x 8 bytes = 2 KiB | 4 x 256 x 4 bytes = 4 KiB | 8 x 256 x 4 bytes = 8 KiB |
| cache lines | 32 | 64 (16 per table) | 128 (16 per table) |
| index bits one line reveals | top 5 of 8 | top 4 of 8 | top 4 of 8 |
| what each index is | register XOR data byte | register XOR data byte | 4 lookups register XOR data byte, **4 lookups the data byte alone** |

Who could look: Qubes shares no memory pages between qubes (no Flush+Reload) and runs with SMT
off, so what remains is Prime+Probe on the shared last-level cache from another core (or on
private caches after a context switch). Victims that matter: copies of private files between
honest qubes (qvm-copy, qvm-move, backup restore, `qvm-copy-to-vm` from dom0), watched by an
uninvolved third qube. dom0 unpacking updates leaks nothing of value (public, compressed
packages sent by the UpdateVM itself).

- **Slicing-by-8:** in tables 0-3 the cache line used is exactly the **high nibble of the data
  bytes at offsets 4-7 modulo 8** (on the sending side these are file offsets 4-7 mod 8, as each
  `copy_file()` call starts at a 64 KiB boundary). Those tables never "fill up", so this stays visible **at any
  sampling granularity**: a coarse attacker sees which high nibbles occur, a finer one how often.
  In Fable's noise-free model, **44.6% of 3089 system files (64 KiB to 8 MiB) are unique by their
  sequence of line sets per 64 KiB chunk, against 0.7% by length alone** with today's code or
  slicing-by-4; for **tiny files**, where the whole computation is one window, up to **about 45 of
  the 256 bits of a random 32-byte key** (noise-free idealisation, less in practice). **File names
  and header fields** (mode, nanosecond times) go through the same function and the same tables.
  Gemini's model shows the classes that become distinguishable: small integer arrays, numeric CSV,
  hex digests, PEM/Base64 keys, UTF-8 CJK versus Cyrillic versus English text. It does not give
  byte order, low nibbles, or bytes at offsets 0-3; **compressed and encrypted data show nothing**.
  It is a new side channel from an honest qube, not a new covert channel (cooperating qubes have
  better ones).
- **Today's loop and slicing-by-4:** every index is masked by the running register, which depends
  on everything before it including the file header (nanosecond times). After about 0.75 us
  (today) or 0.6 us (slicing-by-4) every line of the tables has been touched for every kind of data
  (Fable's model over 12 kinds of data; my model: 32/32 and 64/64 lines in every 4 KiB window), so
  a set-level attacker sees only "a checksum is being computed", which the copy reveals anyway.
  **Slicing-by-4 keeps the property that no index depends on the data alone, but not the identical
  pattern:** 64 lines in 4 tables instead of 32 lines in 1 table, 4 instead of 5 index bits per
  line, all four lookups of a step use the register from the start of the step, and it needs about
  1 KiB instead of 0.5 KiB of data to touch every line (about the same time). For inputs shorter
  than that, the touched set is a 64-bit instead of a 32-bit pattern; it is a function of the data
  and the unknown register, so it cannot classify data. Neither reviewer counts it as a new channel.
- **Proportion:** an attacker who could single-step another qube would learn at least as much from
  today's loop (5 bits per byte against 4), but that is not achievable between qubes. Finding the
  right cache sets of another qube's private copy of the library is hard, and recent CPUs with a
  non-inclusive last-level cache (recent Intel, AMD Zen) make it much harder; older Intel laptops
  with an inclusive cache are the realistic target. Programs that later open the copied file
  usually have far richer data-dependent cache behaviour. The brief's rule is categorical, so
  slicing-by-8 is rejected anyway.
- **Not proposed:** a table-free checksum (carry-less multiply) would be faster and independent of
  the data, but it is architecture-specific code in front of untrusted data in dom0, a separate
  decision (Fable 5.7).

### 6.2 Verifier corrections and how they are handled

| concern (source) | handling |
|---|---|
| no zlib (first-round verifiers, coordinator) | in-tree C loop, no new dependency |
| same result for every input and split, incl. length 0, alignment, partial blocks, > 4 GiB | unit test (4.1), differentials against upstream, the installed library and Fable's/Gemini's harnesses (4.4) |
| endian-safe, no unaligned-access UB | byte loads only; UBSan clean with gcc and clang; `-m32` compile; big-endian untested |
| `Crc32_ComputeBuf(x, NULL, 0)` returns `x` | unchanged by construction; tested; zlib-like mutant caught |
| values wider than 32 bits | exact old result kept; tested; two guard mutants caught, incl. Gemini's non-empty truncation mutant |
| `copy_file()` reads at most min(sizeof buf, remaining) | code unchanged; offset and trailer checks; unbounded-read mutant caught |
| slicing-by-8 creates a new cache side channel (Gemini, Fable) | **rejected; slicing-by-4 is the deliverable** |
| "slicing-by-4 keeps today's behaviour" too strong (Gemini, Fable) | 6.1 now says: same property, not the identical pattern |
| slicing-by-4 buffer commit quoted the slicing-by-8 figure (Gemini, Fable) | message rewritten with measured slicing-by-4 numbers |
| "still limited by the qrexec data channel" unsupported (Fable) | removed from both checksum commits; all four commits say "not shown to make copies finish sooner" |
| receiver figure only with both ends patched; nothing measured through qrexec (Fable) | stated in the summary, in 5.1 and in the buffer commit message |
| slicing-by-4 never ran through real qrexec (Fable) | live lab run done, both directions, negative controls (5.4) |
| test fails on upstream only because of the chunk pin (Fable) | stated in 4.2 |
| `copy-file.c` coverage omitted (Gemini) | given in 4.2 |
| `.text +6.3 KiB` wrong (Fable) | corrected in section 2 |
| dom0 updates are no confidentiality victim (Gemini, Fable) | stated in 6.1 |

### 6.3 Invariants

- **dom0 keeps treating qube data as untrusted.** In `qfile-dom0-unpacker` (dom0 updates, backup
  restore) and the qube's setuid `qfile-unpacker` the only changes are a pure function over a
  bounded buffer already in memory (no allocation, no parsing, no I/O, constant tables) and a
  larger read bounded by `sizeof buf` and the remaining file size. Validation, `O_NOFOLLOW`,
  `O_TMPFILE`, size and file limits, chroot and privilege dropping are untouched. No new mapping,
  channel, privilege or policy. Wire format and CRC values are unchanged; old and new ends work
  together (library level on AWS and real HW, live in the lab).
- **No new timing channel between qubes:** see 6.1; this is why slicing-by-4 was chosen.
- **The CRC is not a security control:** a malicious peer can compute it, and for
  `qubes.ReceiveUpdates` the untrusted UpdateVM is the side that compares.
- **Stack:** 64 KiB in `copy_file()`, which does not recurse; all callers are single-threaded; the
  kernel stack guard gap (1 MiB) is larger than the frame.

## 7. Regression risks

- Correctness: low (same function by tests, mutants, differentials and live mixed-version copies;
  `copy_file()` keeps its bounds).
- Size: `.text` +128 bytes, `.rodata` +2 KiB.
- A caller running `copy_file()` on a thread with a tiny stack would need 60 KiB more; none exists
  in the Qubes repositories.
- Progress callbacks 16 times less frequent; the only user reports every 15 MB.
- The test pins 64 KiB chunks; a future buffer change must update it (intended).
- `filecopy-test` needs `memfd_create`, `fork` and `socketpair` (Linux, glibc 2.27+); it now runs in
  the RPM `%check` too.
- Open upstream PRs #148 and #150 also touch `qrexec-lib/unpack.c`; no overlap.
- A future "optimisation" to slicing-by-8 or 16 would bring the side channel back; the code
  comment in `crc32.c` says why not to.

## 8. Not done / limits

- No measurement through real qrexec and no end-to-end qvm-copy timing: the change is not shown
  to make copies finish sooner.
- Big-endian not tested; 32-bit only compile-checked.
- `tar2qfile` (backup restore) not run; it uses the same `copy_file()`.
- No cache attack of any kind was tried; section 6.1 is analysis and models.
- "Real hardware" is a 4-vCPU qube with other sessions running; one repetition of the installed
  baseline was disturbed (shown as a wider range).

## 9. Files

Scripts: `gen-crc32.py` (tables; `SLICES=4` plus `s4-comment.py` gives the primary `crc32.c`),
`run-tests-s4.sh` (primary tests and mutants), `export-and-checks.sh` (exports, release4.3, CI
coverage, ABI), `finalize-branches.sh` (branch layout and messages), `build-s4-libs.sh`,
`bench-local-s4.sh` (real HW), `live-dom0-s4.sh` (lab), `fcpair.c`, `crcdiff.c`, `crcvariants.c`,
`footprint-model.py`, `test-alt-s4.sh`; the slicing-by-8 era scripts `run-tests.sh`,
`bench-aws.sh`, `bench-local.sh`, `live-dom0.sh` are kept for the record. Logs: see
`logs/README.md` (primary versus rejected).
