# Adversarial verification of `impl-filecopy-crc` (verifier: Fable, anthropic/claude-fable-5-2)

Report under review: `notes/impl-filecopy-crc.md`. Branches `perf/filecopy-crc` (slicing-by-8,
`f9deb3a`, `f83ee6f`) and `perf/filecopy-crc-slice4` (slicing-by-4, `981cd5c`, `411fdc3`) on
qubes-linux-utils `caf6beb` (still the upstream tip, checked on api.github.com today; issue
QubesOS/qubes-issues#5866 is open, no competing PR among the 8 open PRs).
Everything I ran is in `aws:/srv/qubes-lab/runs/perf-broad-20261208/verify-fable-filecopy-crc/`
(scripts, logs, 348 KiB; build trees and test data deleted).

## Recommendation in one paragraph

**Use slicing-by-4 plus the 64 KiB buffer (`perf/filecopy-crc-slice4`). Do not use slicing-by-8.**
Both variants compute exactly the same checksum as today and both are safe for dom0 and the
setuid unpacker. But slicing-by-8 looks up half of its tables with plain data bytes, so which
cache lines it touches follows the data being copied, and that stays visible however coarsely an
attacker in another qube samples the shared cache. Today's loop and slicing-by-4 mix every table
index with the running checksum, so after about half a microsecond they have touched every
line of their tables whatever the data is. Under the brief's rule "nothing that creates a new
timing channel between qubes", slicing-by-8 fails and slicing-by-4 passes. The price is small:
on the user's hardware slicing-by-4 already gets 82% of the CPU saving of slicing-by-8
(measured by me, section 4). No attack was tried by anyone; this ruling rests on analysis and a
model, and must not be described as a demonstrated leak.

## Verdict table

| # | Claim in the report | Verdict |
|---|---|---|
| 1 | Slicing-by-8 returns the same value as today for every input, split, alignment, NULL/0 and wide previous value (§2, §4.4) | **CONFIRMED** (re-run + own harness, 0 mismatches) |
| 2 | Slicing-by-4 alternative is equally correct (§1, §6.3) | **CONFIRMED** (same checks; I added clang and `-m32`, which the report had not run for it) |
| 3 | 64 KiB buffer never reads past the file data and changes no unpacker validation (§3, §6.2) | **CONFIRMED** |
| 4 | New test fails on upstream and passes after; 6 mutants are caught (§4.2, §4.3) | **CONFIRMED-WITH-CORRECTIONS** (fails only on the chunk-size pin, see 3.1) |
| 5 | CPU-s/GiB tables, real hardware and AWS (§5.1, §5.2, §5.4) | **CONFIRMED-WITH-CORRECTIONS** (arithmetic right, slicing-by-8 reproduced; receiver figure is harness-only, see 4.2) |
| 6 | Slicing-by-4 on real hardware "estimated 0.95-1.0 CPU-s/GiB per side" (§6.3) | **CONFIRMED by measurement**: 0.96-0.99 sending, 0.96-1.02 receiving |
| 7 | Live lab interop in both directions with negative control (§5.3) | **UNVERIFIED by me** (log read and consistent; not re-run because of the disk notice; slicing-by-8 only, slicing-by-4 never ran through real qrexec) |
| 8 | dom0 keeps treating qube data as untrusted; CRC is not a security control; stack use is safe (§6.2) | **CONFIRMED** |
| 9 | Slicing-by-8 only reveals "what kind of data, not the content" (§6.3) | **CONFIRMED-WITH-CORRECTIONS**: understated, see 1.4 |
| 10 | Slicing-by-4 "keeps today's behaviour" (§6.3, summary) | **CONFIRMED-WITH-CORRECTIONS**: same property, not the identical pattern, see 1.5 |
| 11 | Slicing-by-8 as the default deliverable | **DOWNGRADED**: breaks invariant 2 on a strict reading; ship slicing-by-4 |
| 12 | No end-to-end speed claim | **CONFIRMED-WITH-CORRECTIONS**: the report is careful, but both commit messages state as fact that "a copy between qubes is still limited by the qrexec data channel"; nothing here shows that |
| 13 | release4.3 backport applies and passes | **CONFIRMED** (`qrexec-lib/` diff main..release4.3 is empty; my ASan+UBSan run of the branch passes) |
| 14 | Big-endian safe | **UNVERIFIED** (no toolchain; by reading, only single-byte loads and shifts of values, so no endian dependence) |

## 1. The key question: side channels

Evidence tier for this whole section: **source reading, the disassembly of the built library,
and a standalone model. No Prime+Probe was run.** Attack-speed figures come from published work
as I remember it, not from a measurement here.

### 1.1 What each loop does to the cache

| | today (byte loop) | slicing-by-4 | slicing-by-8 |
|---|---|---|---|
| tables | 1 x 256 x 8 bytes = 2 KiB | 4 x 256 x 4 bytes = 4 KiB | 8 x 256 x 4 bytes = 8 KiB |
| cache lines | 32 | 64 (16 per table) | 128 (16 per table) |
| index bits one line reveals | top 5 of 8 | top 4 of 8 | top 4 of 8 |
| what the index is | register XOR data byte, always | register XOR data byte, always | 4 lookups: register XOR data byte; **4 lookups: data byte alone** |

Checked in the build: `crcTable.0` sits at `0x42c0` (64-byte aligned) in all three libraries,
and the slicing-by-8 loop loads `0xc00(%rsi,%rdx,4)`, `0x800(...)`, `0x400(...)`, `(%rsi,%rdi,4)`
with `%rdx`/`%rdi` taken straight from `0x4(%rcx)` to `0x7(%rcx)` (`objdump -d lib-s8.so`).
So in slicing-by-8 the line touched in tables 0-3 is exactly the high nibble of the data bytes
at offsets 7, 6, 5, 4 of every 8-byte step. In `copy_file()` each call starts at a 64 KiB
boundary of the file, so these are the bytes at **file offsets 4-7 modulo 8** on the sending side.

### 1.2 What an attacker in another qube can see

Qubes share no memory pages, so Flush+Reload is out; SMT is off, so there is no sibling thread.
What remains is Prime+Probe on the shared last-level cache from another core (or on the
private caches after a context switch on the same core). Three attacker strengths:

**A. Every single lookup, in order (not achievable between qubes; nobody can single-step
another qube).** All three leak heavily, and today's code leaks the *most* per byte: 5 bits of
(register XOR byte) per data byte against 4 for both new variants. If the attacker also knew the
register, this gives content in all three cases. So on this purely theoretical level today's
code already leaks at least as much, and neither variant makes it worse.

**B. The set of lines touched in a window (classic Prime+Probe; a sweep over these tables
takes tens of microseconds, i.e. tens of KiB of data).** Model results (`fp.log`, 12 kinds of
data, 2 MiB each):

```
windows that did NOT touch every line     byte loop   slice-4   slice-8 mixed   slice-8 data-only
W = 256 bytes  (zeros, 8192 windows)          80        5488        8192             8192
W = 512 bytes  (zeros, 4096 windows)           0          82        2753             4096
W = 1024 bytes (zeros, 2048 windows)           0           0          31             2048
W = 2048 bytes and larger                      0           0           0              all
```
The first three columns are the same (within noise) for zeros, 0xFF bytes, a repeated 4-byte
word, small 64-bit integers, floats, hex digits, English text, Cyrillic UTF-8, source code, an
ELF binary, gzip data and random data; chi-square of line use against uniform is 23-38 (31
degrees of freedom) for the byte loop and 53-75 (60) for slicing-by-4 for all twelve. With the
measured speeds on the user's CPU (byte loop 0.67 GB/s, slicing-by-4 1.7 GB/s, slicing-by-8
3.1 GB/s) "every line touched" is reached after about **0.75 microseconds today, 0.6 with
slicing-by-4 and 0.65 for the mixed tables of slicing-by-8**. A set-level attacker therefore
sees the same thing for every kind of data with today's code and with slicing-by-4: "a
checksum is being computed", which the copy already reveals.

The data-only tables of slicing-by-8 never saturate. Lines touched out of 64, per 64 KiB chunk:
zeros 4, hex digits 8, Cyrillic text 20, source code 28.6, English text 36.4, floats 40.3,
ELF 63.2, gzip and random 64.

**C. How often one line is touched (Prime+Scope style: one cache set, first touch timed to
tens of cycles, re-armed every few thousand cycles).** Today and with slicing-by-4 the waiting
time for a given line is geometric with a rate that does not depend on the data (1/32 per byte,
1/16 per step). With the data-only tables of slicing-by-8 the rate *is* the frequency of that
high nibble at that byte position, so repeated samples give the attacker a histogram.

### 1.3 Does today's code already leak the same thing?

**No, not at any granularity an attacker in another qube can reach.** Only in the
single-lookup model A does today's code leak as much (more, in fact). In models B and C today's
observable is constant after about 0.75 microseconds, and below that it is a function of the
data *and* the running register, which depends on everything before it including the header
(file times with nanoseconds). I found no existing data-dependent lookup elsewhere in the copy
path (read, write, vchan, copy loops). The honest caveat in the other direction: programs that
later open the file (editors, decompressors) have far richer data-dependent cache behaviour, so
the *practical* extra risk of slicing-by-8 is small. The brief's rule is categorical, though.

### 1.4 Correction to §6.3: what slicing-by-8 exposes is more than "the kind of data"

It exposes, per observation window, **which high nibbles occur (coarse attacker) or how often
(finer attacker) among the bytes at offsets 4, 5, 6 and 7 modulo 8**. Consequences the report
does not mention:

- **Known files can be recognised.** Model (`fingerprint.py`, `fingerprint.log`): 3089 distinct
  files of 64 KiB to 8 MiB from the AWS host's `/usr`. With a noise-free line set per 64 KiB
  chunk, 1379 files (44.6%) have a unique sequence; with today's code or slicing-by-4 only the
  number of chunks is visible and 22 files (0.7%) are unique. 880 files (28.5%) show nothing but
  their length even with slicing-by-8 (compressed or dense binary data). This is an idealised
  upper bound, not an attack.
- **Structure of large files**: zero or sparse regions of disk images, text against binary
  sections, the upper halves of little-endian 64-bit numbers.
- **Small files: part of the content.** For a short file the whole computation is one window.
  The set of high nibbles of half the bytes is visible without knowing the register: at most
  about 45 of the 256 bits of a random 32-byte key in a noise-free idealisation (4 x 11.26 bits,
  computed exactly), less in practice because the header and file-name calls touch the same
  tables.
- **File names and header fields** go through the same function (`pack.c:37`, `unpack.c:98`):
  characters 5-8, 13-16, ... of each name, and bytes 4-7 of every 8 of the 32-byte header (the
  mode and the two nanosecond time fields, `libqubes-rpc-filecopy.h:37-45`), land in the
  data-only tables.

It does not give the order of bytes, the low nibbles, or anything about bytes at offsets 0-3.
Compressed and encrypted files show nothing. dom0 unpacking updates leaks nothing of value
(public, compressed packages); `qvm-copy-to-vm` from dom0 would expose statistics of dom0 files.
Two cooperating qubes gain nothing new (they already have faster cache covert channels), so this
is a new *side* channel from an honest qube, not a new covert channel.

Practical difficulty, to keep this in proportion: the attacker must find the right cache sets
of another qube's private copy of the library, and on CPUs whose last-level cache is not
inclusive (recent Intel, AMD Zen) hot table lines stay in the victim's private caches, which
makes this much harder. Older Intel laptops with an inclusive cache, common among Qubes users,
are the realistic target.

### 1.5 Correction: slicing-by-4 keeps the property, not the identical pattern

"Keeps today's behaviour" (summary and §6.3) is too strong. The differences:

- 4 tables and 64 lines instead of 1 table and 32 lines; one line reveals 4 index bits instead
  of 5 (less per lookup).
- The index sequence differs: inside a 4-byte step all four lookups use the register from the
  start of the step, today each byte uses the register after the previous byte.
- It needs about 1 KiB instead of 0.5 KiB of data to touch every line (same time, about 0.6
  against 0.75 microseconds). For inputs shorter than that, the touched set is a 64-bit instead
  of a 32-bit pattern. In both cases it is a function of the data and the unknown register, so
  it cannot classify data; it could at most confirm a fully known candidate in a noise-free
  single observation with a search over the register. I do not count this as a new channel.

What does carry over exactly: every lookup index is a register byte XORed with a data byte, and
no lookup is indexed by data alone. The slicing-by-4 commit message words this correctly.

Also correct in the §5.4 table: "cache lines used depend on the data? no" should read "only
through the running checksum (looks random for every kind of data)".

## 2. Correctness of both variants

All on the AWS host, gcc 13.3.0, `-Wall -Wextra -Werror -fsanitize=address,undefined
-fno-sanitize-recover=all` (`build.sh`, `tests-and-mutants.log`):

```
up-finaltest     BUG: copy_file() copied 197608 bytes in 49 chunks, the first of 4096 bytes; ... exit=134
up-crctest       exit=0
s8-c1            exit=0        s8-final         exit=0
s4-c1            exit=0        s4-final         exit=0
s4-c1-fulltest   BUG: ... 49 chunks ...  exit=134
up-s4test        BUG: ... 49 chunks ...  exit=134
r43-final        exit=0
```
Slicing-by-4 additionally: clang 18.1.3 ASan+UBSan exit 0; `gcc -m32 -O2 -Wall -Wextra -Werror`
compile of `crc32.c` OK.

Own differential harness (`vdiff.c`, built with ASan+UBSan), loading my builds of upstream,
slicing-by-8 and slicing-by-4 in one process and comparing them with each other, with a
bit-at-a-time reference and with zlib 1.3:

```
cases=239487 mismatches=0 chained192MiB=0x1d888021 zlib=0x1d888021
```
Cases: NULL and empty buffer for 9 special and 100 000 random previous values (half wider than
32 bits); **every table entry alone** (register 0, one non-zero byte at each of 16 positions,
all 256 values); register/data byte pairs at each position of a step; every length 0-1100 at
alignments 0-16 with 32-bit and wide previous values; lengths within 20 bytes of 4 KiB and
64 KiB; zeros, 0xFF, counter and text patterns; exact-size heap buffers; a 192 MiB stream fed
to the three builds in 4 KiB, 64 KiB and random pieces. Negative control (one table bit flipped):
37 431 mismatches. Because the update is linear, "every table entry alone is right" plus the
loop structure is a proof for all 32-bit inputs, not just a sample.

Code review (`crc32.c` of both branches): the fast path runs only if the register fits in 32
bits, otherwise the old byte loop handles the whole buffer; no pointer arithmetic happens for
length 0, so `NULL` is never touched; all loads are single bytes; indices are masked or
provably below 256; the table type change to `uint32_t` does not change any value. The exported
symbols (27) and `NEEDED` entries are identical for both variants. The libraries the
implementer benchmarked have byte-identical `.text` and `.rodata` to my own builds.

`copy_file()`: the diff is one line (`buf[4096]` to `buf[65536]`). `count` is still
`min(sizeof buf, size - written)` (`copy-file.c:19-22`); the unpacker's name, path, size and
quota checks (`unpack.c:198-231`) run before the call and are untouched; `qfile-agent`'s progress
callback only acts every 15 MB (`qfile-agent.c:56`). The 64 KiB frame is smaller than the
kernel's stack guard gap, and no caller is threaded.

## 3. Test quality

3.1 **Why it fails on upstream.** Only because of the assertion that data moves in 64 KiB
chunks. That is a pin on a performance property, not a bug that upstream has; say so plainly in
any PR text. The checksum tests pass on upstream by design, so commit 1 has no failing-before
test, and cannot have one (the function's results do not change). I agree this is the honest
way to do it.

3.2 **Mutants.** The 6 original mutants are credible and I reproduced all 6 on slicing-by-4.
One weakness: `no-32bit-guard` is caught by the zero-length check, not by the wide-value data
test. I added 8 more per variant; all 16 are caught, each by the check that should catch it:

```
wide-keephigh   previous value wider than 32 bits: CRC 0xd4d4befbe7, expected 0x6879d694
last table entry, top bit   byte value: CRC 0xe522df69, expected 0x6522df69   (s4: 0xa144df1c / 0x2144df1c)
nomask          crc32.c: runtime error: index 16777165 out of bounds for type 'uint32_t [256]'
shift           byte value / check value mismatch
crc-count       copy_file() from a stream: CRC mismatch (CRC over the requested, not the read, size)
buf128k         copied 197608 bytes in 2 chunks, the first of 131072 bytes
plus1           Assertion `lseek(infd, 0, SEEK_CUR) == (off_t)size' failed (one byte too many)
skip-tail-crc   copy_file(): CRC 0x543df86e, expected 0x95822c37
```
3.3 The test is deterministic (fixed seed), takes about 1 s under ASan, and needs
`memfd_create`, `fork` and `socketpair`. It will run in the RPM `%check`
(`rpm_spec/qubes-utils.spec.in:105`) and GitLab CI (`.gitlab-ci.yml:14`); I found no `check` call in
`debian/rules` or the top-level `Makefile`, so the Debian build does not seem to run it.
Cosmetic: the slicing-by-4 branch keeps the words "8-byte step" in the test and commit message.

## 4. Measurements

4.1 **Arithmetic.** I recomputed every range in §5.1, §5.2 and §5.4 from the logs; all match.
Savings (1.45 + 1.7 = about 3.2 CPU-s per GiB) are right.

4.2 **Corrections.**
- The receiver figure only holds when both ends are patched and in the two-process harness.
  The implementer's own logs show a patched receiver behind an unpatched sender at 1.16-1.21
  CPU-s/GiB (real hardware, slicing-by-8) and 2.0 (AWS, slicing-by-4), because it then gets 4 KiB
  pieces. Through real qrexec the receiver reads whatever the qrexec agent delivers; nobody
  measured that. The summary sentence "to about 0.7 each" needs this condition.
- "Real hardware" means inside a 4-vCPU qube on the user's machine with other sessions running.
  Stated in the report; fine.
- The two commit messages give different baselines (0.65 and 0.7 GB/s) because they come from
  harnesses with different piece sizes. Harmless; unify.
- ".text +6.3 KiB" is `.rodata` +6144 bytes and `.text` +176 bytes.

4.3 **New real-hardware numbers (mine, `realhw-s4.txt`, same harness and libraries, 128 MiB
random file on ext4, 6 rounds each, interleaved, load 1.8, 14.3 CPU-s in total).**

| library on both ends | sender CPU-s/GiB | receiver CPU-s/GiB | checksum alone |
|---|---|---|---|
| upstream `main` | 2.12 - 2.16 | 2.34 - 2.42 | 669 - 685 MB/s |
| **slicing-by-4 + 64 KiB** | **0.96 - 0.99** | **0.96 - 1.02** | 1732 MB/s (x2.6) |
| slicing-by-8 + 64 KiB | 0.67 - 0.73 | 0.68 - 0.75 | 3069 MB/s (x4.5) |

Both ends together: 4.5 today, 2.0 with slicing-by-4 (saves 2.6), 1.4 with slicing-by-8 (saves
3.1). Slicing-by-8 buys 0.55 CPU-seconds per GiB more than slicing-by-4. Harness wall-clock
rates were noisy (171-748 MB/s) and mean nothing. No end-to-end claim is supported by any of
this, and typical-desktop impact is low: a few CPU-seconds per GiB copied.

## 5. Things to fix before anything is published or sent upstream

1. Make `perf/filecopy-crc-slice4` the deliverable; keep slicing-by-8 only as a documented,
   rejected alternative. Rename the "ALTERNATIVE" patches accordingly.
2. Rewrite §6.3 with the precise statement from 1.4 and 1.5, labelled "analysis and model, no
   attack tried".
3. In both commit messages, replace "A copy between qubes is still limited by the qrexec data
   channel" with "this is not shown to make copies finish sooner".
4. State the receiver-side condition from 4.2 next to every "0.7" or "1.0 CPU-s/GiB" figure.
5. Run the slicing-by-4 library once through real qrexec in the lab (both directions, with the
   negative control) when disk space allows; so far only slicing-by-8 ran live.
6. Big-endian remains untested; say so in the PR.
7. A table-free checksum (carry-less multiply) would be both faster and independent of the data,
   but it is architecture-specific code in front of untrusted data in dom0; that is a separate
   decision and not part of this recommendation.

## 6. What I did not do

No Prime+Probe experiment; no live lab re-run; no big-endian run; no end-to-end qvm-copy
timing. Package freshness of the lab was not relevant to my checks (all user-space builds on the
AWS host and one library-level run in this qube).
