# Adversarial Verification of `impl-filecopy-crc` (`gemini`)

Reviewed report: `/srv/qubes-lab/runs/perf-broad-20261208/notes/impl-filecopy-crc.md`
Reviewed repository & branches: `/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc/qubes-linux-utils`
- `perf/filecopy-crc` (`f9deb3a`, `f83ee6f` on `caf6beb` = slicing-by-8 + 64 KiB buffer)
- `perf/filecopy-crc-release4.3` (`4ac7a23`, `105dde7` on `252cbdb` = slicing-by-8 + 64 KiB buffer on `release4.3`)
- `perf/filecopy-crc-slice4` (`981cd5c`, `411fdc3` on `caf6beb` = slicing-by-4 + 64 KiB buffer)
Reviewed patches: `/srv/qubes-lab/runs/perf-broad-20261208/patches/qubes-linux-utils/filecopy-crc-*.patch`
Upstream source checked against: `/srv/qubes-lab/runs/perf-broad-20261208/src/qubes-linux-utils` (`caf6beb0f4a5`), `qubes-core-agent-linux` (`573c5c057134`), `qubes-core-admin-linux` (`a2ff2c3b2864`).

---

## Clear Recommendation: **Use `slice-4` (`perf/filecopy-crc-slice4`) — Reject `slice-8`**

1. **Reject `slice-8` (`perf/filecopy-crc`) under Brief Hard Invariant 2 (*"nothing that creates a new timing channel between qubes"*):**
   - Today's byte-wise Sarwate loop indexes its table exclusively with `(crc ^ byte) & 0xFF`. Because the IEEE 802.3 CRC-32 polynomial is primitive over `GF(2)` (period `2^32 - 1`) and `pack.c`/`unpack.c` hash the 32-byte `struct file_header` (including `atime_nsec`/`mtime_nsec`) and filename before file contents, every >=256–512 B window (~0.35–0.75 µs, shorter than one cross-core LLC Prime+Probe sweep) touches **all 32/32 cache lines** regardless of plaintext distribution.
   - `slice-8` indexes four of its eight 1 KiB tables (`crcTable[0..3]`, **64 cache lines = 4 KiB**) with **raw unmasked plaintext bytes** `byteBuf[4..7]` (`cache_line = byte >> 4`). A co-resident untrusted third qube probing those 64 shared-LLC sets (~2.5–4 µs per sweep vs ~21 µs per 64 KiB CRC call plus syscall/vchan pacing gaps) can observe a **64-bit upper-nibble presence signature (`4 mod-8 byte lanes x 16 upper-nibble bins`) every ~8–16 KiB** when another qube copies secret files via `qvm-copy`/`qvm-move` or restores backups (`tar2qfile`). Moreover, report §6.3 slightly **understates** what this leaks: beyond "zeros vs text vs random", it distinguishes 64-bit integer/pointer arrays (`4/64` lines), numeric CSV (`8/64`), lowercase hex digests/seeds (`12/64`), PEM/Base64 keys (`28/64`), UTF-8 CJK (`26/64`, line `14`) vs Cyrillic (`44/64`, line `13`) vs ASCII English, and spatial offset maps of sparse/plaintext/encrypted sections.
2. **Adopt `slice-4` (`perf/filecopy-crc-slice4`) + 64 KiB `copy_file()` buffer (after fixing Commit 2's commit message):**
   - In `slice-4`, **100% of table lookups** (all 4 lanes of the main loop and the `0..3` byte tail loop) remain XOR-masked by the 32-bit pseudorandom CRC register (`(c_j ^ p_j)`). Although `slice-4` touches 64 cache lines (4 KiB) rather than 32 (2 KiB), it runs 2.4x faster per byte and saturates all 64/64 cache lines in **~0.31 µs (~512 B)** — **faster in wall-clock cycles than today's byte loop saturates 32 lines (~0.37 µs for 256 B)** — with zero dependence on plaintext byte classes.
   - `slice-4 + 64 KiB` already captures **~79% (measured on AWS: `3.11 / 3.93 CPU-s/GiB`) to ~81% (real-HW CRC decomposition: `~2.59 / 3.18 CPU-s/GiB`)** of `slice-8 + 64 KiB`'s total endpoint CPU savings, leaving only `~0.30 CPU-s/GiB` per endpoint on the table while halving `.rodata` growth (`+2 KiB` vs `+6 KiB`) and preserving Qubes' cross-qube cache-footprint invariance.
   - **Required patch fix before merge:** Amend the cherry-picked commit message of `perf/filecopy-crc-slice4` Commit 2 (`411fdc3`, `filecopy-crc-ALTERNATIVE-slice4-0002-*.patch`), which currently falsely states *"Together with the previous commit the CPU time per GiB copied goes from about 2.1 to 0.7 seconds ... and from 2.4 to 0.7 seconds"* — `0.7 s` is the `slice-8` number, not `slice-4` (`~0.95–1.0 s` estimated on real HW; `1.25–1.31 s` vs `2.77–2.89 s` measured on AWS).

---

## Summary Verdict Table

| Item / Claim | Verdict | Evidence & Required Corrections |
|---|---|---|
| **Key Question (Sec. 6.3):** Side-channel comparison of today vs `slice-8` vs `slice-4` | **DOWNGRADED (`slice-8` REJECTED; `slice-4` CONFIRMED-WITH-CORRECTIONS)** | Author deserves credit for surfacing the issue honestly, **but** `slice-8` breaks Brief Invariant 2 (*"nothing that creates a new timing channel between qubes"*) during `qvm-copy`/`qvm-move` of secret files against an uninvolved co-resident LLC Prime+Probe attacker, and §6.3 understates the leak granularity (`4 mod-8 lanes x 16 upper-nibble bins` per ~8–16 KiB window, not merely "zeros, text, random"). `slice-4` does not have *physically* identical cache geometry (64 lines / 4 KiB vs 32 lines / 2 KiB), so "keeps today's behaviour" needs that physical qualification, **but** `slice-4` preserves 100% CRC-state-masked indexing and saturates all 64 lines in ~0.31 µs independently of plaintext content. Note: `dom0` `qubes.ReceiveUpdates` is **not** a meaningful confidentiality victim (RPMs are public and sent by the untrusted `UpdateVM`). |
| **Commit 1 (`crc32.c`):** Bit-exact correctness of both `slice-8` (`f9deb3a`) and `slice-4` (`981cd5c`) across all inputs, `NULL`/0-length, `>32-bit` `inCrc32`, alignment, endianness, ABI | **CONFIRMED** | Algebraically identical over `GF(2)`; all `2,048` (`slice-8`) and `1,024` (`slice-4`) table constants independently regenerated and matched (`True`). Re-ran GCC 13.3 + Clang 18.1 `ASan+UBSan`, `-m32` ILP32 compile check, `git am` on `main` and `release4.3`, and an independent `PROT_NONE` guard-page + wide-init split harness across `stock`, `slice-4`, and `slice-8`: **0 errors, 0 mismatches**. Byte loads eliminate endianness and alignment UB; `if (crc32 == (uint32_t)crc32)` preserves exact 64-bit `unsigned long` semantics when `inCrc32 > UINT32_MAX`; `bufLen == 0` never evaluates pointer arithmetic on `NULL`. |
| **Commit 2 (`copy-file.c`):** 64 KiB buffer (`f83ee6f` / `411fdc3`) bounds, unpacker validation, stack safety | **CONFIRMED-WITH-CORRECTIONS** | Code change (`char buf[4096]` -> `char buf[65536]` at `copy-file.c:14`) is minimal and safe: `count = min(65536, size - written)` (`copy-file.c:19-22`) never over-reads into the next `struct file_header`; `unpack.c:223-231` checks `LLONG_MAX` and `bytes_limit` (`EDQUOT`) beforehand; `copy_file()` does not recurse; `qfile-agent.c:57` reports progress every `15 MB`. **Correction:** `filecopy-crc-ALTERNATIVE-slice4-0002-*.patch` (`411fdc3`) has a copy-pasted commit message claiming `0.7` CPU-s/GiB combined with Commit 1 (true only for `slice-8`, not `slice-4`). |
| **Tests & Mutants (`filecopy-test.c`, Sec. 4):** Pre-fail/post-pass, sanitizer cleanliness, mutation kills | **CONFIRMED-WITH-CORRECTIONS** | Commit 2 fails pre-fix (`49` chunks of `4096` B, exit 134) and passes post-fix (`4` chunks). Commit 1 is pure equivalence (passes pre-fix by design) and is validated via mutants. **Corrections:** (a) author's `mut-no-32bit-guard` (`if (1)`) failed trivially on `NULL, len=0` rather than testing non-empty wide `inCrc32` — we tested a stronger mutant (`if (bufLen >= 8)`), confirming `test_crc_wide_previous_value()` still kills it (`rc=134`); (b) author did not run Clang sanitizers, `-m32`, `release4.3` `git am`, or the 6 mutants on `perf/filecopy-crc-slice4` — we ran all of them and all pass / kill; (c) §4.2 quotes `crc32.c` `100%` gcov line coverage while omitting `copy-file.c` (`76.92%`, `20/26` lines; untouched read/write error branches). |
| **Measurements & Labelling (Sec. 5):** Tier separation, arithmetic, no end-to-end speed claim | **CONFIRMED** | All arithmetic in §5.1–5.4 matches raw logs (`logs/realhw-bench.txt`, `fcpair-aws.txt`, `alt-slice4-aws.txt`, `crcvariants-{realhw,aws}.txt`, `live-lab.txt`). Evidence tiers (`real HW`, `AWS`, `lab`, `standalone model`) are strictly separated, lab package freshness is honestly marked unverified, negative-control traces are saved, and end-to-end `qvm-copy` wall-time speedup is explicitly **not** claimed anywhere. |

---

## 1. Focus (1) — Deep Side-Channel & Cross-Qube Cache-Timing Analysis

### 1.1 Qubes OS 4.3 Microarchitectural Threat Model & Relevant Call Paths
- **Hardware isolation & shared resources:** Qubes OS 4.3 runs with `smt=off` (no sibling hyperthreads sharing L1D/execution ports) and disables cross-qube page sharing (`KSM`/dedup). Each running qube loads its own private guest-physical frames backing `/usr/lib64/libqubes-rpc-filecopy.so.2`, ruling out cross-qube **Flush+Reload** / **Evict+Reload**. However, all physical cores share the **Last-Level Cache (L3 / LLC)** (and on hybrid Intel CPUs such as the user's Core Ultra 7 270K Plus, 4 E-cores within a Skymont cluster also share a 4 MiB L2 cache if Xen schedules two qubes onto the same E-core cluster). Consequently, **cross-qube Prime+Probe** on shared cache sets is in scope under Brief Hard Invariant 2: *"nothing that creates a new timing channel between qubes"*.
- **Which file-copy flows process secret data?**
  1. **Cross-qube `qvm-copy` / `qvm-move` (`qfile-agent` in sender qube, `qfile-unpacker` in receiver qube), backup restore (`tar2qfile`), and `dom0` `qvm-copy-to-vm` / `qvm-copy-from-vm` on sensitive files — HIGH RELEVANCE:** Neither the sender nor the receiver is the attacker (if either endpoint is compromised, it already has the file). The attacker is an **uninvolved third qube** (e.g., an untrusted browser or network qube) co-resident on another core conducting Prime+Probe while the user copies confidential files (SSH/GPG keys, passwords/seeds, documents, databases) between trusted qubes (e.g., `vault` -> `work`).
  2. **`dom0` unpacker during `qubes.ReceiveUpdates` (`qfile-dom0-unpacker`) — LOW / NO CONFIDENTIALITY RELEVANCE:** During `qubes.ReceiveUpdates`, `qfile-dom0-unpacker` hashes GPG-signed public RPM packages that were just downloaded and transmitted by the untrusted `UpdateVM` (`sys-firewall` / `sys-whonix`) itself. Nothing in those RPM bytes is secret from `UpdateVM`; at most, a *different* uninvolved non-network qube could observe coarse payload-class activity during a dom0 update (whose timing and volume are already visible in LLC). Thus **the decisive case for Invariant 2 is `qvm-copy` / `qvm-move` / `tar2qfile` on secret user files**.

### 1.2 What Today's Code (`stock` Sarwate Byte Loop) Leaks vs. Hides
- **Layout (`readelf -s` on `stock/libqubes-rpc-filecopy.so.2`):** `crcTable.0` sits at `.rodata` offset `0x42c0` (64-byte cache-line aligned), size `2048` bytes (`256 x 8-byte unsigned long` on LP64) = **32 cache lines** (`8` entries/line, `line = ((crc ^ byte) & 0xFF) >> 3`).
- **What leaks today:** Only **transfer activity and coarse duration/byte volume** (when `libqubes-rpc-filecopy.so.2` is actively touching its 32 table lines and how long each file burst lasts).
- **Why plaintext byte distribution does NOT leak today:**
  1. Every lookup index `(c_t ^ b_t) & 0xFF` is masked by the low byte of the 32-bit CRC register `c_t`. Because the IEEE 802.3 polynomial `P(x)` (`0x04C11DB7`, reflected `0xEDB88320`) is **primitive** over `GF(2)`, the state update `c_{t+1} = A^8 c_t + B b_t` is a maximum-length 32-bit LFSR (period `2^32 - 1` bytes = 4 GiB - 1 even on an all-zero file, except for the `2^{-32}` fixed point `c = 0`, i.e., `inCrc32 == 0xFFFFFFFF`).
  2. Before `copy_file()` hashes a single content byte (`pack.c:169-171`, `unpack.c:232,343,372`), `crc32_sum` first hashes the 32-byte `struct file_header` (containing `atime`, `atime_nsec`, `mtime`, `mtime_nsec`, `filelen`, `mode`, `namelen`) and `filename`. Thus `c` is already scrambled by nanosecond metadata and touches most of the 32 cache lines before secret content begins.
  3. By coupon-collector expectation (`32 * H_32 ≈ 130` bytes), `stock` touches all 32 cache lines in ~130–256 bytes (~0.20–0.38 µs on Core Ultra 7 270K Plus) — **shorter than a single cross-core LLC Prime+Probe round** (~2–4 µs across sliced LLC sets with `smt=off`). Across every >=512-byte window, `stock` touches **32/32 cache lines** regardless of data content.

### 1.3 Why `slicing-by-8` Creates a Materially Stronger Cache-Timing Channel (and Understatement in §6.3)
- **Layout (`both/libqubes-rpc-filecopy.so.2`):** `crcTable.0` at `0x42c0`, size `8192` bytes (`8 x 256 x uint32_t`) = **128 cache lines** (`16` lines/table, `16` entries/line).
- **Unmasked indexing in `crcTable[0..3]` (`crc32.c:366-369`):**
  ```c
  crcTable[3][byteBuf[4]] ^ crcTable[2][byteBuf[5]] ^
  crcTable[1][byteBuf[6]] ^ crcTable[0][byteBuf[7]];
  ```
  Half of the tables (`64` cache lines = `4 KiB`) are indexed directly by raw plaintext bytes at offsets `4, 5, 6, 7 (mod 8)` with **zero CRC-state masking**. Accessing `crcTable[7 - j][b]` (`j ∈ {4,5,6,7}`) touches cache line `L = b >> 4` — the **raw upper nibble (`0x0..0xF`)** of plaintext byte `b` at lane `j mod 8`.
- **Temporal & spatial resolution against a Prime+Probe observer:** On real HW (`3.1 GB/s`), hashing one `64 KiB` buffer takes **~21 µs** (~28 µs on AWS), separated by `read()`/`write()` syscalls and 64 KiB vchan ring pacing (typical `qvm-copy` wall rate 60–300 MB/s -> ~200–1,000 µs per 64 KiB chunk!). Probing 64 specific LLC sets takes only ~8,000–12,000 cycles (~2.5–4 µs). An attacker can therefore sample the **64-bit `(lane, upper-nibble)` presence bitmap once every ~8–16 KiB** (or per file in multi-file copies).
- **Independent extended model (8 realistic payload types, `init = 0x89abcdef`):**

  | Payload Type | `stock` (512 B / 8 KiB) | `slice-4` (512 B / 8 KiB) | `slice-8` `T0..T3` (512 B / 8 KiB) | Active Cache Lines in `slice-8` `T0` (`byte[7] >> 4`) |
  |---|---|---|---|---|
  | All zeros (`0x00`) | `32/32` / `32/32` | `63-64/64` / `64/64` | **`4/64` / `4/64`** | `[0]` |
  | 64-bit LE integer array | `32/32` / `32/32` | `64/64` / `64/64` | **`4/64` / `4/64`** | `[0]` (bytes `4..7` of small `uint64_t` are `0x00`!) |
  | Numeric CSV (`0-9 , . - \n`) | `32/32` / `32/32` | `63-64/64` / `64/64` | **`8/64` / `8/64`** | `[0, 2, 3]` |
  | Lowercase hex / SHA-256 seeds | `32/32` / `32/32` | `63-64/64` / `64/64` | **`11-12/64` / `12/64`** | `[0, 3, 6]` |
  | UTF-8 CJK text | `32/32` / `32/32` | `63-64/64` / `64/64` | **`26/64` / `26/64`** | `[0, 5, 7, 8, 9, 10, 11, 14]` (`0xE_` lead, no `12,13`) |
  | PEM / Base64 OpenSSH private key | `32/32` / `32/32` | `63-64/64` / `64/64` | **`28/64` / `28/64`** | `[0, 2, 3, 4, 5, 6, 7]` (`1` and `8..15` cold) |
  | UTF-8 Cyrillic text | `32/32` / `32/32` | `63-64/64` / `64/64` | **`38-43/64` / `44/64`** | `[0, 2, 4, 5, 6, 7, 8, 9, 10, 11, 13]` (`0xD_` lead, no `14`) |
  | Encrypted / compressed (`urandom`) | `32/32` / `32/32` | `63-64/64` / `64/64` | **`59-64/64` / `64/64`** | `[0..15]` |

  **Conclusion on `slice-8`:** Report §6.3's remark (*"tell what kind of data is being copied (zeros, text, random or compressed), not the content"*) slightly understates the channel: `slice-8` exposes character-set class (hex vs numeric vs Base64/PEM vs binary), human-language UTF-8 script (ASCII vs Cyrillic/Greek vs CJK), 8-byte struct/column alignment, and an ~8–16 KiB spatial map of sparse/plaintext/encrypted regions inside copied files. That is a **new cross-qube timing/cache channel** absent today, so `slice-8` must be rejected under Invariant 2.

### 1.4 Does `slicing-by-4` Keep Today's Access-Pattern Profile *Exactly*?
- **Not *physically* identical, but *information-theoretically equivalent* (zero plaintext-class leakage):**
  1. **100% CRC-state-masked indexing:** Every lookup in `slice-4` (`crc32.c:218-221`, `T3[(c ^ p[0]) & 0xFF]`, `T2[((c >> 8) ^ p[1]) & 0xFF]`, `T1[((c >> 16) ^ p[2]) & 0xFF]`, `T0[(c >> 24) ^ p[3]]`, plus `T0[(crc32 ^ *byteBuf) & 0xFF]` for `0..3` tail bytes) XORs the plaintext byte with a byte of the 32-bit CRC register `c`. Because `gcd(32, 2^32 - 1) = 1`, `A^{32} = x^{32} mod P(x)` also has full multiplicative order `2^32 - 1` (`16 GiB - 4` bytes period), so even repeating 4-byte patterns cannot trap `c` in a short cycle (outside the `2^{-32}` fixed point `c*(w)`).
  2. **Physical differences vs. today and why they are benign:**
     - `slice-4` uses **4 KiB = 64 cache lines** (`4 x 16` lines at `0x42c0..0x52c0`, crossing one 4 KiB page boundary at `0x5000`) instead of `2 KiB = 32 cache lines`, and probes each table once per 4 bytes instead of 1 table once per byte.
     - Consequently, `slice-4` needs ~2x as many *bytes* (~305–512 B vs ~130–256 B) to touch 100% of its lines (`13–16/16` per table at 256 B, `63–64/64` total at 512 B, `64/64` at >=1 KiB), and `0..3` tail bytes touch only `T0`.
     - Neither difference leaks plaintext information: (a) in **wall-clock time**, `slice-4` is 2.4x faster per byte (`1.67 GB/s` vs `0.68 GB/s`), so it hashes 512 B and saturates all 64 lines in **~0.31 µs** — *faster* than `stock` hashes 256 B to saturate 32 lines (~0.37 µs), and still ~10x shorter than an LLC Prime+Probe sweep; and (b) for tiny transfers (<512 B total including the two 32-byte `file_header`s and filename), which lines are hit or missed depends solely on the pseudorandom CRC register `c` (seeded by nanosecond file timestamps), never on plaintext byte values.

---

## 2. Focus (2) — Correctness, Edge Cases, Sanitizers & 64 KiB Buffer Safety

### 2.1 `Crc32_ComputeBuf()` (`slice-8` and `slice-4`)
- **Algebraic & Table Verification:** By `GF(2)` linearity of the reflected Sarwate recurrence `S(c, b) = (c >> 8) ^ T_0[(c ^ b) & 0xFF]`, 4 steps from 32-bit state `c = (c_0, c_1, c_2, c_3)` on `(p_0..p_3)` equal `⊕_{j=0}^3 T_{3-j}[c_j ^ p_j]`, and 8 steps equal `(⊕_{j=0}^3 T_{7-j}[c_j ^ p_j]) ⊕ (⊕_{j=4}^7 T_{7-j}[p_j])`. An independent Python script regenerated `T_0..T_7` from `0xEDB88320` and verified **all 2,048 hex literals** in `perf/filecopy-crc` (and `perf/filecopy-crc-release4.3`) and **all 1,024 hex literals** in `perf/filecopy-crc-slice4` (`exact_match: True`).
- **C Semantics, Promotions, Alignment, Endianness, `NULL`/0-length, and `>32-bit` `inCrc32`:**
  - **Byte loads only:** `byteBuf` is `const unsigned char *`; no `uint32_t *` aliasing, no unaligned word loads, and no endianness dependence.
  - **Integer promotions:** `0xFFFFFFFF` has type `unsigned int` and zero-extends to `unsigned long` (`0x00000000FFFFFFFFUL`), matching upstream `crc32.c:95` identically. In `((c >> 24) ^ byteBuf[3])`, `c >> 24` (`uint32_t`, `0..255`) XOR `byteBuf[3]` (`0..255`) is strictly in `0..255` without needing `& 0xFF`. In the tail/fallback loop `(crc32 >> 8) ^ crcTable[0][...]`, `crcTable[0][...]` (`uint32_t`) zero-extends to `unsigned long`, matching the old `unsigned long crcTable[256]` (whose entries all had upper 32 bits `0`).
  - **`NULL` / 0-length:** When `bufLen == 0`, neither the `bufLen >= 8` (`>= 4`) loop nor the `bufLen > 0` loop executes; `byteBuf` is never dereferenced and **no `NULL + 0` pointer arithmetic** occurs (clean under Clang/GCC UBSan `pointer-overflow` / `null`). Returns `(inCrc32 ^ 0xFFFFFFFFUL) ^ 0xFFFFFFFFUL == inCrc32` for all 64-bit `inCrc32`.
  - **`>32-bit` `inCrc32` on LP64:** Whenever `inCrc32 >> 32 != 0`, `crc32 = inCrc32 ^ 0xFFFFFFFFUL` also has `crc32 >> 32 != 0`, so `crc32 == (uint32_t)crc32` is false and the entire call falls back to the original byte loop on `unsigned long`, preserving bit-for-bit behaviour even for out-of-contract 64-bit start values.
- **Independent Verification Runs Performed on AWS (`/dev/shm`, cleaned up):**
  - `git am` of both patch sets (`default` and `ALTERNATIVE-slice4`) onto `origin/main` (`caf6beb`) and `origin/release4.3` (`252cbdb`): **all 4 cleanly applied**.
  - Built and ran `make check` (`validator-test` + `filecopy-test`) under **GCC 13.3.0** and **Clang 18.1.3** with `-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all`, plus `-m32` ILP32 freestanding compile check, on **both** `perf/filecopy-crc` and `perf/filecopy-crc-slice4`: **all PASS**.
  - Wrote and ran an independent spot-check binary (`spot.c`) loading `stock`, `slice-4`, and `slice-8` `.so` side-by-side with `dlopen`:
    1. Buffers of lengths `0..257` placed flush against an `mprotect(..., PROT_NONE)` guard page (`area + pagesize - len`) so any 1-byte over-read triggers an immediate `SIGSEGV`;
    2. `len = 0` with both `NULL` and a `PROT_NONE` address across 32-bit and 64-bit `inCrc32`;
    3. All-`0x00`, all-`0xFF`, and `0xAA/0x55` patterns at alignments `0..7` and lengths `0..137`;
    4. Chained multi-call splits (step sizes `1..19` bytes) starting from `inCrc32 = 0x8000000112345678UL` (where upper bits shift into the low 32 bits mid-stream across call boundaries).
    Result: **`ALL SPOT CHECKS PASSED`** (`stock == slice-4 == slice-8` on every call).

### 2.2 `copy_file()` 64 KiB Buffer (`copy-file.c:14`) & Patch Hygiene
- **Stream bounds & unpacker validation:** `copy-file.c:19-22` computes `count = (size - written > (int)sizeof(buf)) ? sizeof buf : (size - written)`. `(int)sizeof(buf) == 65536` (no `int` overflow), and `read(infd, buf, count)` never reads past `size`, leaving the next `struct file_header` intact in fd `0`. All unpacker checks in `unpack.c:223-231` (`untrusted_hdr->filelen > LLONG_MAX`, `bytes_limit` / `EDQUOT`, `wait_for_space`) execute *before* `copy_file()` and are untouched. `ioall.c` (`copy_fd_all`) is untouched.
- **Stack & progress callbacks:** `copy_file()` is a leaf helper for `S_ISREG` files (never live across `do_fs_walk()` directory recursion), and all in-tree callers (`qfile-agent`, `qfile-dom0-agent`, `tar2qfile`, `qfile-unpacker`, `qfile-dom0-unpacker`) are single-threaded processes on the default 8 MiB main stack. `qfile-agent.c:57` gates notifications on `PROGRESS_NOTIFY_DELTA` (`15,000,000` bytes).
- **Correction required on `perf/filecopy-crc-slice4` Commit 2 (`411fdc3`):**
  `patches/qubes-linux-utils/filecopy-crc-ALTERNATIVE-slice4-0002-qrexec-lib-copy-file-data-in-64-KiB-chunks.patch` was cherry-picked verbatim from `perf/filecopy-crc` (`f83ee6f`), so lines 23–25 of the patch still read:
  > *"Together with the previous commit the CPU time per GiB copied goes from about 2.1 to 0.7 seconds on the sending side and from 2.4 to 0.7 seconds on the receiving side."*
  When paired with `slice-4` (`981cd5c`), the combined endpoint cost is **not** `0.7` s/GiB (it is `1.25–1.31` vs `2.77–2.89` CPU-s/GiB measured on AWS, and `~0.95–1.0` CPU-s/GiB estimated on real HW). Amend that sentence before submitting `perf/filecopy-crc-slice4`.

---

## 3. Focus (3) — Test & Mutant Quality Assessment

- **Pre-fix fail / post-fix pass:** Verified. Commit 2's test (`test_copy_file_regular` + `test_copy_file_stream`) genuinely fails on upstream `copy-file.c` (`49` chunks of `4096` B vs expected `4` chunks of `65536, 65536, 65536, 1000` B, exit 134) and passes post-fix. Commit 1's CRC test is a pure functional equivalence test against bit-wise `reference_crc32()` (passes on upstream `crc32.c` by design), so **mutation testing** is the right discriminator for Commit 1.
- **Mutant audit (including gaps we closed independently):**
  1. `test_crc_every_byte_value()` seeds `previous = 0xFFFFFFFF` (`c = 0`) with 8-byte runs of every byte `0..255`, guaranteeing every entry `[0..7][0..255]` (`[0..3][0..255]` in `slice-4`) is deterministically exercised even without relying on random buffers.
  2. **Author's `mut-no-32bit-guard` subtlety:** Replacing `if (crc32 == (uint32_t)crc32)` with `if (1)` caused `c = (uint32_t)crc32; ... crc32 = c;` to execute even for `bufLen == 0`, so it died immediately inside `test_crc_known_values()` (`NULL buffer, 0 bytes`) without testing `test_crc_wide_previous_value()`. We ran a **stronger 7th mutant** (`if (bufLen >= 8)` without `crc32 == (uint32_t)crc32`) on both `perf/filecopy-crc` and `perf/filecopy-crc-slice4`; `test_crc_wide_previous_value()` caught both immediately (`BUG: previous value wider than 32 bits: CRC 0x60cd8ae7, expected 0x6879d694 (previous value 0xd4b47371a792183b, 2259 bytes)`, `rc=134`).
  3. **`slice-4` mutant coverage:** Author only ran the 6 mutants on `slice-8`. We ran all 6 mutants (`table-entry` on `crcTable[3]`, `swapped-tables` on `crcTable[2]`/`crcTable[1]`, `no-32bit-guard`, `null-returns-0`, `tail-off-by-one`, `unbounded-read`) plus `strong-32bit-mutant` on `perf/filecopy-crc-slice4`: **7/7 mutants killed (`rc=134`)**.
- **Minor coverage & build-system notes:**
  - `logs/tests-final-ci-coverage-check.txt` shows `crc32.c` at `100.00%` (`22/22` lines) and `copy-file.c` at `76.92%` (`20/26` lines; report §4.2 only quoted `crc32.c`). The 6 unexecuted lines in `copy-file.c` are `COPY_FILE_READ_ERROR`, `COPY_FILE_WRITE_ERROR`, and `copy_file_status_to_str()`, which were untouched by the patch.
  - As accurately noted in §1, `make -C qrexec-lib check` runs in GitLab CI (`.gitlab-ci.yml:16`) and RPM `%check` (`rpm_spec/qubes-utils.spec.in:134`); Debian's `debian/rules` does not invoke `qrexec-lib` `check` (same as existing `validator-test`).

---

## 4. Focus (4) — Measurements, Arithmetic & Cost-Benefit Summary

- **Arithmetic & honesty check:** Recomputed all figures in §5.1–5.4 from raw logs:
  - Real HW (`disp4869`, Core Ultra 7 270K Plus, 128 MiB ext4 `fcpair`): installed `2.13–2.16` (sender) + `2.35–2.44` (receiver) = `~4.53 CPU-s/GiB` -> `slice-8 + 64 KiB` `0.64–0.72` + `0.66–0.70` = `~1.35 CPU-s/GiB` (`~3.18 CPU-s/GiB` saved, `~12.7 CPU-s` per 4 GiB).
  - Real HW CRC-only (`crcvariants-realhw.txt`, 64 KiB chunks): byte loop `1.55–1.62 CPU-s/GiB` (`665–691 MB/s`), `slice-4` `0.643 CPU-s/GiB` (`1669 MB/s`, **2.4–2.5x**), `slice-8` `0.346–0.347 CPU-s/GiB` (`3095–3101 MB/s`, **4.5–4.7x**).
  - AWS (`Xeon 6975P-C`, 1 GiB `/dev/shm` `fcpair`, interleaved in `alt-slice4-aws.txt`): stock `2.78–2.81` + `2.86–2.88` = `5.66 CPU-s/GiB`; `slice-4 + 64 KiB` `1.25–1.27` + `1.27–1.31` = `2.55 CPU-s/GiB` (**saves `3.11 CPU-s/GiB`**); `slice-8 + 64 KiB` `0.83–0.89` + `0.87–0.91` = `1.73 CPU-s/GiB` (**saves `3.93 CPU-s/GiB`**).
- **Evidence labelling:** Clean throughout. Real HW, AWS, nested lab (pass/fail + negative-control checksum mismatch traces only; package freshness explicitly marked unverified), and the standalone Python cache-footprint model are never conflated, and **no end-to-end `qvm-copy` wall-clock speedup is claimed**.
- **Why `slice-4` is an easy call:** Moving from `stock` to `slice-4 + 64 KiB` eliminates **~80%** of the removable CPU waste (`~2.6 CPU-s/GiB` on real HW, `3.11 CPU-s/GiB` on AWS) with zero new dependency, `+2 KiB` `.rodata`, and zero degradation of cross-qube cache side-channel resistance, whereas reaching for the last `~0.30 CPU-s/GiB` per endpoint in `slice-8` introduces an unnecessary raw-plaintext cache-line footprint across 64 LLC lines.
