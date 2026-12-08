# Maintenance area: updates, backup/restore, template installation

Reviewer area: `maintenance`. Date: 2026-12-08. Sources: upstream default branches listed in
`notes/upstream-commits.txt` (qubes-core-admin 73933dd1f5c4, qubes-core-admin-client 9bd168a0688e,
qubes-core-admin-linux a2ff2c3b2864, qubes-core-agent-linux 573c5c057134,
qubes-desktop-linux-manager 61f1abeab488). All line numbers refer to those commits.

The lab dom0 runs older packages (qubes-core-dom0 4.3.53, qubes-core-dom0-linux 4.3.26,
qubes-core-admin-client 4.3.36). I grep-checked the installed files: every code path cited below has
the same logic in the lab packages.

Raw numbers, scripts and prototype diffs:
`aws:/srv/qubes-lab/runs/perf-broad-20261208/maintenance/` (see `RESULTS.txt`).

## Evidence tiers used

- **live lab**: measured in the nested Qubes 4.3.2 lab. These are lab-only numbers.
- **real hardware**: read-only observation of this disposable qube (`disp4869`) on the user's real
  Qubes 4.3 machine.
- **microbenchmark**: run on the AWS host (Xeon 6975P-C). Where possible it runs the *upstream code
  itself*, not a re-implementation. These cores are fast, so a laptop core will need more time for
  gzip and Python loops.
- **source reading**: nothing was run.

### Lab limitations during this window

New qubes did not start (qrexec timeouts). This also hit other sessions' `pb-*` qubes, so it is a
lab-wide problem. Because of that, I did all lab work on a *halted* throwaway qube:

- I imported 500 MiB of data into the throwaway qube's private volume with `qvm-volume import`.
- I backed it up and verified the backup.
- I removed the qube and the backup files afterwards.

What I could not measure live because of this:

- the per-qube cost of the qube side of `qubes-vm-update`;
- the network bytes of an update check.

### Retracted interim result

An early replica run suggested that starting the next chunk's scrypt in advance made backups
"1.5x faster". I re-measured it with dom0-like scrypt limits and per-process memory sampling. The
gain came from two key derivations running at the same time, plus noise in scrypt's
self-calibration. With one key derivation at a time, the gain is 0-10%, which is within noise.
Finding 4 uses the corrected numbers.

---

## Ranked findings

### 1. Template install wastes minutes gzip-compressing the whole template only to decompress it again (twice)

**Where**

- `qubes-core-admin-client/qubesadmin/tools/qvm_template.py:844-852` (`extract_rpm`: `['rpm2archive', "-"]`
  piped into `tar xz ...`)
- `qubesadmin/tools/qvm_template_postprocess.py:103-115` (`import_root_img`: `['rpm2archive', '-']`
  piped into `tar xzSOf - '*/root.img.part.*' | tar xSOf -` piped into the volume import)

**What happens today**

By default, `rpm2archive` writes a **gzip-compressed** tar. tar's `z` flag then decompresses it
right away. The template payload goes through this round trip twice:

1. once in `extract_rpm`. Here tar must read the whole stream only to keep `root.img.part.00`, a
   few small files and the symlink trick from issue #8876.
2. once more in `import_root_img`.

gzip compression runs on a single core and is the slowest stage, so it sets the pace of the install.

**Evidence**

- **Live lab (dom0, rpm 4.20.1):** a template-shaped RPM piped through `rpm2archive -` is reported
  as "gzip compressed data". With `rpm2archive -n -` it is reported as "POSIX tar archive".
- **Real template size:** I read the RPM header of `qubes-template-fedora-44-xfce-4.3.0-202609140233`
  over an HTTP range request. Payload is zstd -19; the archive inside is 5,903,711,104 bytes
  (`root.img.part.00`..`05`).
- **Microbenchmark** on a template-shaped RPM (same layout, 1.10 GB archive of real ELF libraries):
  - `extract_rpm` pipeline: **34.0 s → 1.5 s**
  - import pipeline: **36.5 s → 2.3 s**
  - The reconstructed `root.img` has the same sha256 with and without the fix.

**Typical-desktop impact**

These are estimates, scaled from the measured numbers:

- For fedora-44-xfce, the current pipelines do about 6.3 min of single-core gzip work on this fast
  core; probably more on a laptop core. With the fix this drops to about 20 s.
- This applies to every `qvm-template install`, `reinstall`, `upgrade` and `downgrade`, including the
  GUI template manager. Users do this for each new template release.

**Minimal fix**

- Add `-n` to both `rpm2archive` calls.
- Drop `z` from both tar calls.

Prototype: `proposed-qvm-template-rpm2archive-n.diff`, with 8 changed lines in code and tests. The
upstream tests give 143 OK on the unpatched tree. With the fix but the old test expectations, 5 tests
fail because they assert the exact command lines. With updated expectations, 143 OK.

**Security argument**

- The template RPM is signature-verified before extraction, and that does not change: `rpmcanon`
  with the repository key runs at download time, and `rpmkeys --checksig` runs for local files.
- The stream between `rpm2archive` and `tar` passes between two dom0 processes. tar still parses the
  same archive members with the same filters; only the gzip wrapper is removed.
- No qube data is parsed in a new way. No trust boundary or policy changes. Invariants 1 and 2 are
  untouched.

**Regression risk:** low. It needs `rpm2archive -n`, which I verified exists in rpm 4.18.2 and 4.20.1;
R4.3 dom0 has 4.20.

**Upstream:** I found no issue. `-n` was not used when core-admin-client PR #201 (2021) switched to
`rpm2archive`.

---

### 2. Backups are capped by single-core gzip and by one scrypt key derivation per 100 MiB, run strictly one after another

**Where**

- `qubes-core-admin/qubes/backup.py:55`: `DEFAULT_COMPRESSION_FILTER = "gzip"`
- `:339`: chunks of 100 MiB
- `:626-685`: `_split_and_send` starts a new `scrypt enc` for every chunk, and only after the
  previous one has exited
- `:199-234`: `launch_scrypt`

**What happens today**

- Each chunk's `scrypt` tunes itself so that its key derivation takes at most 5 s of CPU, and a
  derivation is never cheaper than half of that.
- So every 100 MiB of *compressed* output costs about 2.5-5 s of key derivation on any hardware.
  Faster machines get stronger parameters, not shorter time.
- Only one key derivation runs at a time. That puts a ceiling of roughly 20-40 MiB/s on compressed
  output.
- On compressible data the ceiling is gzip -6 running on one core.

**Evidence**

`scrypt -v` output:

- lab dom0: N=2^18, r=8, p=6, 268 MB, "approximately 4.5 seconds (limit: 5.0 seconds)", 3.3-3.7 s
  wall per call
- AWS: N=2^21, 4.2 s per call

Live lab backup of the same 500 MiB qube (6 key derivations: header, qubes.xml and 4 data chunks):

| Run | Wall time | Notes |
|---|---|---|
| backup, default gzip | **44.7 s** | never more than 1 scrypt at once; scrypt busy in 70 of 74 samples |
| backup, `--compress-filter zstd` | **25.6 s** | 40 of 43 samples busy, so the run is bound by key derivation |
| `--verify-only` restore | 20.5 s (gzip) / 21.8 s (zstd) | |

Microbenchmark of compression alone on 1.07 GB of ELF libraries:

| Compressor | Time | Output |
|---|---|---|
| gzip | 45.5 s (23.5 MB/s) | 362 MB |
| zstd | 5.9 s | 342 MB |
| zstdmt | 2.2 s | |

Microbenchmark running the real upstream `_split_and_send` + `SendWorker`, with scrypt limited to a
dom0-like 512 MiB:

| Input | gzip | zstd |
|---|---|---|
| 1.1 GB libraries | 38.5 s | 13.7 s |
| 600 MiB random data | 27.1 s | 25.5 s (bound by key derivation) |

**Typical-desktop impact**

Backups routinely take hours. For example, 100 GB of mixed data at about 25-45 MB/s of gzip input
takes 40-70 min on a fast core.

- Compressible data (templates, binaries, documents): opt-in zstd is already about **1.7x faster in
  the lab and 2.8x in the microbenchmark**.
- Data that does not compress (media, encrypted files): neither compressor helps, because the run is
  bound by key derivation.

**Minimal fixes**

- (a) Make zstd the default compression for *new* backups. This is a policy decision.
  - It is already an opt-in in `qvm-backup -Z zstd` and in the GUI combo box.
  - Restore already accepts zstd: `restore.py:83` `OPTIONAL_COMPRESSION_FILTERS`.
  - zstd is a hard `Requires:` of qubes-core-admin-client, so every R4.3 dom0 has it (checked with
    `rpm -q --whatrequires zstd`).
  - Existing backups are unaffected. The emergency-restore documentation would need a `zstd -d` line.
  - Related open issues: #8211 and #8291.
- (b) Optional, further speed-up for data bound by key derivation: allow two chunk key derivations
  in flight.
  - In the replica this gave **25-26 s → 14-16 s**, at the cost of one more key-derivation memory
    (0.27-0.54 GB in dom0).
  - Pin `--logN/-r/-p` to the parameters chosen by the first (header) scrypt call. Then concurrent
    load can never lead scrypt to pick weaker parameters. Today p already varies by ±1 between
    chunks.
  - Replica only; not prototyped in real code.

**Security argument**

- (a): compression runs before encryption. The header records the filter, and restore checks it
  against its allow-list, which is unchanged. Per-chunk scrypt encryption and authentication are
  unchanged. No new parsing in dom0. Invariant 1 holds.
- (b): the scrypt tool and per-chunk passphrase strings are unchanged. With pinned parameters, every
  chunk gets exactly the calibrated parameters, never weaker ones. Memory is the only cost.
- The format and chunk boundaries do not change, so existing backups restore as before.

**Regression risk**

- (a): a backup made with zstd cannot be restored where zstd is missing, for example in a manual
  emergency restore. That is why this is a maintainer policy call.
- (b): dom0 memory during backups.

---

### 3. Updater progress output grows with the square of the number of qubes; the GUI does about 2.5 M redundant GTK updates per run

**Where**

`qubes-core-admin-linux/vmupdate/update_manager.py`:

- `:183-185`: `TerminalMultiBar.print` prints every bar.
- `:226-243`: `reset`, `update` and `set_description` each print **all** bars.
- `:328-333`: for each progress item, `feeding()` calls both `set_description` and `update`.

Other places involved:

- The agent reports progress in 0.01% steps, so up to 10,000 lines per qube:
  `agent/source/common/progress_reporter.py:67-74`. dnf5 sends download and rpm callbacks per data
  chunk: `dnf/dnf5_api.py:198-230, 279-298`.
- The GUI runs `qubes-vm-update --just-print-progress`
  (`qubes-desktop-linux-manager/qui/updater/progress_page.py:231-241`). For every "updating" line it
  queues two `GLib.idle_add` calls and sums over all rows (`:269-279`). Yet it only uses
  `int(float(info))`.

So each 0.01% step of any qube becomes 2 × (number of target qubes) lines, and the GUI makes two
GTK updates per line.

**Evidence (microbenchmark running the upstream classes, 10,000 steps per qube)**

| Run | Lines to the GUI | GLib.idle_add calls | GUI CPU |
|---|---|---|---|
| 8 qubes, upstream | 1,280,192 (27.9 MB) | 2,558,268 | **30.4 s** |
| 8 qubes, only the changed bar | 80,016 | | 2.5 s |
| 8 qubes, proposed patch | **816** | | **0.03 s** |

- GUI CPU was measured by replaying the lines into a GTK3 TreeView set up like the updater, using a
  copy of `handle_err_line`, under Xvfb.
- `qubes-vm-update`'s own feeding CPU: 3.7 s → 1.7 s.
- The vmupdate tests pass before and after (45 passed).

**Typical-desktop impact**

- Every GUI update run with several Fedora (dnf5) templates spends tens of seconds of dom0 CPU in
  the GUI process alone, more on a laptop core, and the GUI is sluggish while it happens.
- Debian (apt) reports progress about every 0.5 s, so it sends fewer lines.
- This is a microbenchmark only; I did not measure it in the real dom0 GUI.

**Minimal fix**

`SimpleTerminalBar` prints only its own line, and only when its status or whole percent changes. The
line format is unchanged, so all current parsers keep working.

Prototype: `proposed-vmupdate-progress-lines.diff` (+22/-6 lines).

**Security argument**

- This is formatting between two dom0 processes.
- Untrusted agent output is still parsed by `QubeConnection._collect_stderr` with the same
  sanitizing and the same line and byte limits.
- It also removes the 2·N amplification that a misbehaving qube's progress flood gets today.
- Nothing changes for qubes. Update results and notifications are unchanged.

**Regression risk:** low. No other consumer that needs every bar on every tick was found;
`qubes-dom0-update`'s nested call parses one line at a time.

**Upstream:** I found no issue.

---

### 4. Backups can hold up to about 100 MiB in qubesd and up to about 1.2 GiB of encrypted chunks in dom0 RAM (`/tmp` is tmpfs)

**Where** (`qubes-core-admin/qubes/backup.py`)

- `:1017`: `handle_streams` calls `stream_out.write()` but never `drain()`. While scrypt derives its
  key and is not reading, the whole chunk piles up in qubesd's asyncio write buffer.
- `:842`: `tempfile.mkdtemp()` puts the work directory in `/tmp`, which is tmpfs in dom0
  (qubesd has `PrivateTmp=no`).
- `:916`: `asyncio.Queue(10)`. Encrypted 100 MiB chunks pile up there whenever the target is slower
  than the producer: up to 10 queued, plus one being written and one being sent.

**Evidence (live lab)**

- qubesd RSS: 59.8 MB before; peaks of 190.7 MB (gzip run), 193.4 MB (zstd run) and 248.3 MB (slow
  target); 88.4 MB afterwards.
- With a slow target (a FIFO drained at about 0.9 MB/s), **all 363 MB** of encrypted chunks sat in
  dom0's `/tmp` for about 6 min.

Microbenchmark, real upstream code against the prototype:

- qubesd-like peak RSS: 115-239 MiB → **73-76 MiB**.
- Run time is the same within noise: 27.1/25.5/38.5/13.7 s against 27.3/23.8/40.2/14.9 s, single
  runs.
- scrypt peak memory is the same (0.50 GiB), so only one key derivation runs at a time.

**Typical-desktop impact:** up to about 1.2 GiB less dom0 RAM pressure during long backups to slow
targets (USB 2 sticks, SD cards, Wi-Fi shares) or with fast compressors. qubesd's transient peak is
about 100-165 MiB lower.

**Minimal fix** (prototype `proposed-backup-bounded-buffer.diff`)

1. Call `await drain()` with a 16 MiB write-buffer limit per scrypt.
2. Once the current chunk's scrypt is provably reading, start the *next* chunk's scrypt. Its key
   derivation then overlaps the streaming of this chunk, still one derivation at a time. This keeps
   the bounded buffer from slowing gzip-bound backups.
3. Change the send queue from 10 to 2.

An unused pre-started scrypt is killed and its file is removed. It is never queued.

Tests:

- Functional check with sizes 0, 1, chunk±1, 3×chunk and 3×chunk+5: chunk names and contents are
  identical to upstream, with no stray files.
- Upstream `qubes.tests.backup` and `qubes.tests.tarwriter`: 18 OK. The TC_10 mock first needed an
  async `drain` and transport limits; without them it raises `TypeError`.
- Output decrypts with the same passphrase scheme and restores to a bit-identical image.

**Security argument**

- Only buffering and scheduling change. The scrypt invocation, passphrase strings, per-chunk
  authentication, chunk boundaries, names and order are all the same.
- No new parsing and no change to what is sent.
- Peak dom0 memory is lower.

**Regression risk:** medium. This is asyncio cancel and error code, covered by tests and the
functional check, but I did not run it inside a real qubesd backup.

**Upstream:** I found no issue about qubesd buffering or `/tmp` staging.

---

### 5. Every qube, including disposables, re-downloads package metadata 5 min after start, even when the template is already flagged

**Where**

- `qubes-core-agent-linux/vm-systemd/qubes-update-check.timer:6-7`: `OnBootSec=5min` and
  `OnUnitActiveSec=2d`.
- `vm-systemd/qubes-sysinit.sh:11,33`: the check is on by default for the "AppVM" type.
- `qubes-sysinit.sh:37`: the `DispVM)` branch never matches. dom0 writes `/qubes-vm-type=AppVM` for
  disposables (`qubes-core-admin/qubes/ext/r3compatibility.py:50-59`; intended, see #1935).
- `package-managers/upgrades-installed-check:33,42`: `dnf check-update` / `apt-get update`.
- In dom0, a hint from a template-based qube can only *set* `updates-available` on its template.
  Hints are ignored while the template is running or the qube is outdated
  (`qubes-core-admin/qubes/api/misc.py:127-167`).

**Evidence (real hardware, this disposable)**

- `/qubes-vm-persistence=none`, `/qubes-vm-type=AppVM`, no `/qubes-service/qubes-update-check`
  entry, yet the service is enabled.
- Its last run (2026-12-07 22:01:05-11) used **3.23 s CPU and 294 MB peak memory**, according to
  systemd accounting.

**Typical-desktop impact**

- About 3 s CPU and about 0.3 GB of memory pressure (qmemman balloons the qube up) per qube that
  lives more than 5 min, plus every 2 days. This includes sys-net, sys-firewall, whonix, AppVMs and
  disposables.
- Every qube downloads the same metadata again; I did not measure how much.
- While the template already has `updates-available=True`, which is the normal state between weekly
  updates, the result changes nothing.

**Minimal fix (dom0)**

When writing the qubesdb `/qubes-service/` entries at qube start (`ext/r3compatibility.py`
`write_services`, or `ext/services.py`), write `qubes-update-check=0` if all of these hold:

- the qube is template-based;
- it has no explicit `service.qubes-update-check` feature;
- its nearest updateable template already has `updates-available` set.

Whether disposables should check at all (making the `DispVM)` intent real) changes behaviour, so I
leave that to maintainers.

**Security argument**

- dom0 reads only its own feature data and writes an existing qubesdb service key.
- No qube data is parsed, and no policy or privilege changes. Invariant 1 holds.
- Update notifications are unchanged because the flag is already set. Templates and standalones
  still check themselves. Invariants 2 and 4 hold.

**Regression risk:** low. While the template is flagged, AppVMs no longer refresh its
`last-updates-check` time. That does not matter, because flagged templates are always selected for
update.

---

### 6. Restore decrypts one chunk at a time

**Where**

`qubes-core-admin-client/qubesadmin/backup/restore.py:1584` calls `_verify_and_decrypt`
(`:1212-1256`, `launch_scrypt('dec', ...)` then `communicate()`) synchronously for each chunk.
Extraction already runs in a separate process.

**Evidence**

- Live lab: `--verify-only` takes 20.5-21.8 s for 6 key derivations of about 3.5 s each.
- Microbenchmark of the decrypt stage on 6 chunks: in sequence 24.0 s; 2 in parallel **14.4 s**;
  3 in parallel 10.2 s.

**Typical-desktop impact:** restoring is bound by key derivation at about 20-28 MiB/s of compressed
backup. Restore is how users migrate to a new machine or a new release, so it is long and rare.

**Minimal fix:** keep two `scrypt dec` processes in flight and feed the extractor in order. Only do
this when MemAvailable is more than twice the key-derivation memory, which the backup set at
≤0.125 × the source dom0's RAM.

**Security argument:** every chunk is still fully decrypted and authenticated by scrypt before
extraction. Order and filename checks are unchanged. Parameters come from the backup file, as
today. Memory is the only cost.

**Regression risk:** dom0 memory during restore. I did not prototype this in real code.

**Upstream:** I found no issue. Per-file scrypt comes from #971 (closed); #8291 and #8211 only cover
compression.

---

### 7. The backup's sparse-map scan tests every 512-byte block of the whole volume in Python before any data flows

**Where:** `qubes-core-admin/qubes/tarwriter.py:84-122`. The loop at `:104` slices and compares each
512-byte block. `:179` runs the whole scan before output starts. This path is used for LVM block
devices, which is the default install.

**Evidence (microbenchmark)**

- 0.46 s/GiB in CPU; a 20 GiB empty template root takes 9.1 s.
- With a fast path for all-zero 400 KiB buffers (one `memcmp`): 0.15-0.22 s/GiB; 20 GiB takes 4.5 s.
- The maps are identical on zero, filesystem, random and library images.
- Upstream tarwriter tests: 12/12 OK.

**Typical-desktop impact:** low. A few seconds per volume, roughly 1-2% of a backup.

**Fix:** `proposed-tarwriter-fastzero.diff` (+9 lines).

**Security argument:** the output is byte-identical, and nothing is parsed differently.

---

## Checked, no problem found (or minor)

- **Updates tray widget** (`qui/tray/updates.py`): reacts only to qubesd events, plus a 6-hour
  timer (`:106`). No polling.
- **Restarts after updates**: waiting for shutdowns uses events (`vmupdate/utils.py:32-50`, Admin
  API `shutdown(wait=True)`). No sleep loops.
- **vmupdate scheduling**: templates are updated in parallel with `Pool(max_concurrency or
  cpu_count)`. dom0 → templates → AppVMs order is intentional (fresh agent code, dom0 first).
  Minor: the pool is not capped at the number of targets.
- **Per-qube agent transfer** (`qube_connection.py:139-173`): a tar.gz is built and 6 qrexec calls
  are made per qube. That is well under 1% of an update. Source reading only, because lab qubes
  would not start.
- **`qubes-dom0-update`** (source + live lab timing):
  - About 15-18 `qvm-*` helper launches per run, at 0.19-0.20 s each in the lab, so about 3-4 s.
  - The 91 MB dom0 rpmdb is tarred to the UpdateVM on every run, including the daily cron check
    (`:310-319`).
  - A `pidof` poll with 0.5 s sleeps (`:428`).
  - All of this is small next to the download.
- **`qubes-receive-updates`**: runs `rpmcanon` + `rpmkeys -K` per package, one after another. These
  are digest-speed operations and the step is minor.
- **`qvm-template` download**: rpmcanon streams and verifies; it prints 1 progress line per MiB.
- **Backup progress events**: rate-limited to 1/s (`backup.py:608-620`).
- **Restore**: the free-space wait (1 s polling) only runs when space is low.
- **Agent refresh (dnf5)**: only expires the cache; `rpm -qa` runs twice per update. Fine.
- **Observation (not ranked, source only)**: during restore, the retrieval runs ahead of decryption
  until dom0 has only 500 MB free (`restore.py:1066-1069`, `-w 500M`). Each chunk is written to
  dom0 disk twice, once encrypted and once decrypted. That is SSD churn and disk pressure during big
  restores.

## Files in `maintenance/`

- `RESULTS.txt`: all raw numbers.
- `lab-evidence/`: backup and verify logs, 0.5 s samples.
- Scripts: `bench_sparse.py`, `bench_pipeline.py` (replica), `bench_real_split.py` (real upstream
  code), `bench_progress.py`, `bench_gui.py`, `mk_tpl_rpm.sh`, `check_split.py`.
- Prototype diffs, not committed and no PRs:
  - `proposed-qvm-template-rpm2archive-n.diff`
  - `proposed-vmupdate-progress-lines.diff`
  - `proposed-backup-bounded-buffer.diff`
  - `proposed-tarwriter-fastzero.diff`
