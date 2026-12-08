# Adversarial verification: `maintenance` (updates, backup/restore, template install)

Verifier: `anthropic/claude-fable-5-2` (tag `fable`), 2026-12-08. Report under review: `notes/maintenance.md`.
My scripts: `verify-maintenance-fable/` (tree copies were deleted after the runs; `README.md` there gives the commands).

## What I actually checked, and how

| Tier | What |
|---|---|
| Live lab dom0, read-only | `rpm -q`, `rpm2archive --help`, both `rpm2archive \| tar` pipelines on a real (non-template) RPM, `qubesd` `PrivateTmp`, `/tmp` type |
| Real hardware (`disp4869`) | `qubesdb-read /qubes-vm-type`, `/qubes-service/`, `systemctl show qubes-update-check.service` |
| Small tests on AWS, one core | progress patch vs upstream (real `SimpleTerminalBar`, `feeding()`, `_collect_stderr`); `_split_and_send` functional and error paths; `qubes.tests.backup` + `tarwriter`; sparse-map equivalence; `scrypt` behaviour |
| Source reading | everything else, at the commits in `notes/upstream-commits.txt` |

Not re-run: the reporter's timing benchmarks (GB-scale CPU), the lab backup runs, the GTK replay, and the
`qvm_template` unit tests ("143 OK"; they need an editable install). I checked those numbers only for
arithmetic and internal consistency. No new qube was started.

## Verdicts

| # | Finding | Verdict |
|---|---|---|
| 1 | Template install: `rpm2archive -n` + plain tar | **CONFIRMED**, small corrections |
| 2 | Backup speed: gzip default, one scrypt key derivation per 100 MiB | **CONFIRMED-WITH-CORRECTIONS** (zstd default breaks default restore on R4.2/R4.1) |
| 3 | Updater progress O(N²) | Finding **CONFIRMED**; prototype patch **REFUTED as written** (new dom0 crash on `nan`/`inf` from a qube) |
| 4 | Backup buffering in qubesd and `/tmp` | **CONFIRMED-WITH-CORRECTIONS** (undisclosed wasted scrypt per stream; "same run time" not established) |
| 5 | Update check in every qube; dom0 suppression idea | Observation **CONFIRMED**; proposal **DOWNGRADED** to "needs design" |
| 6 | Restore decrypts one chunk at a time | Observation **CONFIRMED**; proposal **DOWNGRADED** (memory gate rests on unauthenticated data) |
| 7 | Sparse-map scan fast path | **CONFIRMED** (low impact, as stated) |

---

## 1. `rpm2archive -n` — CONFIRMED

**Signature and digest verification before extraction: unchanged on every path.**
`install`, `reinstall`, `upgrade` and `downgrade` all call `install()` (`qvm_template.py:1882-1889`), and
`extract_rpm` is called only from there (`:1284`), after verification:

- downloaded package: `rpmcanon` while downloading (`:719-756`), then `verify_rpm(target_temp, repo_key)`
  with no `nogpgcheck` (`:1099`); `--nogpgcheck` is explicitly ignored (`:1095-1098`);
- package already in the cache: verified again (`:1072`);
- local `.rpm`: `verify_rpm(..., nogpgcheck=args.nogpgcheck)` (`:1158`). With `--nogpgcheck` there is no
  signature check, as today.

`verify_rpm` runs `rpmkeys --checksig` with `_pkgverify_level all` and requires the exact output
`-: digests signatures OK` (`:800-820`). The diff touches none of this. The RPM is reopened for extraction and
again through the `template.rpm` symlink in `qvm-template-postprocess`; that gap exists today and is unchanged.

**`-n` exists in the shipped rpm.** Lab dom0:

```
rpm-4.20.1-1.fc41.x86_64   tar-1.35-4.fc41.x86_64   qubes-core-admin-client-4.3.36-1.fc41
Usage: rpm2archive [OPTIONS]* <FILES>
  -n, --nocompression     create uncompressed archive
```

rpm source: `nocompression` is absent in 4.16.1.3 and present in 4.17.0 and 4.18.0. R4.2 dom0 (fc37) has 4.18.

**Tar member handling is unchanged** (lab dom0, `openssh-server-9.9p1-4.fc41.x86_64.rpm`):

```
tar tv listing sha256: identical for `rpm2archive - | tar tvzf -` and `rpm2archive -n - | tar tvf -`
gunzipped stream 1507840 B, plain stream 1515520 B: "prefix identical", the extra 7680 B are all zero
extract with member filter + --exclude: gz rc=0 0, plain rc=0 0, trees identical
`... | tar xSOf - --wildcards`: same sha256, rc=0 0 0 both ways
rpm2archive -n - | tar xz  -> "gzip: stdin: not in gzip format", rc=2
```

So the plain stream is the gunzipped stream plus end-of-archive padding, and both edits (`-n`, drop `z`) must
ship together.

**Corrections**

- The report says `rpmkeys --checksig` runs "for local files". It also runs for downloaded and cached packages.
- "Drops to about 20 s" is pipeline CPU on the AWS host. On a real install the import is then limited by disk
  writes of about 6 GiB. End-to-end install time was not measured anywhere (no qube could start).
- A backport should add `Requires: rpm >= 4.17`; the spec has no versioned dependency.
- Open PR "Disentangle reusable template logic from `qvm-template` CLI" (core-admin-client) touches the same file.
- Arithmetic checks out: (34.04+36.47) s per 1.096 GB × 5.90 GB = 380 s = 6.3 min.

## 2. Backup throughput — CONFIRMED-WITH-CORRECTIONS

Source claims hold (`backup.py:55, 339, 199-234, 626-685`). `launch_scrypt` passes no limits, so each chunk
self-calibrates. The numbers are consistent: 6 derivations × 3.3-3.7 s ≈ 21 s, matching the 20.5 s verify run
and most of the 25.6 s zstd run; 44.7/25.6 = 1.75; 38.5/13.7 = 2.8. The lab data set was only 40% compressible
and each run is a single run, lab only.

**(a) zstd default — correction on compatibility.** "Restore already accepts zstd" is true only on R4.3 and
later. `OPTIONAL_COMPRESSION_FILTERS` was added on 2025-04-03 ("Enable more common compression filters for
restoring"). The `release4.2` and `release4.1` branches still have:

```
72: KNOWN_COMPRESSION_FILTERS = ('gzip', 'bzip2', 'xz')
125: validator=lambda x: x in KNOWN_COMPRESSION_FILTERS
211: "Unusual compression filter '{f}' found. Use --compression-filter={f} to use it anyway."
```

and their spec has no `Requires: zstd`. So a zstd-default backup fails the default restore on R4.2/R4.1 (the
Qube Manager restore has no override) and works only with `qvm-backup-restore -Z zstd` when zstd is installed.

Is that security-relevant? It does not change confidentiality or integrity: compression still runs before
encryption, the allow-list is unchanged, per-chunk scrypt is unchanged. It is an availability regression for
restoring on an older release and for emergency restore, which is the objection already raised in the open
upstream issue #8211. It stays a maintainer policy decision and should not be presented as free of side effects.

**(b) two key derivations in flight.** Replica only, labelled as such. The pinning argument is sound: an
attacker attacks the cheapest chunk, so pinning to the header's parameters is never weaker than today's
minimum over all chunks. It can pin a low sample, since calibration varies by p±1; pinning fixed values would
avoid that. Restore uses `scrypt dec -f` (`restore.py:315`), so pinned parameters restore anywhere with enough RAM.

## 3. Updater progress — finding CONFIRMED, patch REFUTED as written

The O(N²) output is real (`update_manager.py:183-185, 226-243, 328-333`; two prints of all bars per progress
item). 2 × 8 bars × 8 qubes × 10,000 = 1,280,000 lines matches. 10,000 steps per qube is the maximum the agent
can emit, so "tens of seconds in every GUI run" is an upper bound, not a typical value. Only the GUI and
`qubes-dom0-update` use `--just-print-progress`; the terminal default uses tqdm and is unaffected.

**Sanitization: untouched.** `_collect_stderr`, `sanitize_output` and the line/byte limits are not in the diff.

**GUI-visible state: same.** I drove the real `SimpleTerminalBar` with four random event traces (5 qubes,
backward steps, all final statuses, `DOWNLOAD_ONLY` on and off) and compared what `handle_err_line` derives
after every event: identical hashes, with 45-179 lines instead of 1195-4595. Raw text is not identical: the
`<name> pending None` lines and blank lines disappear, and nothing in the sources reads them. The total
progress bar can lag by one line, which is cosmetic.

**Regression: a qube can now crash `qubes-vm-update`.** dom0 parses the progress with `float(line)` on qube
output (`qube_connection.py:343-346`), which accepts `nan` and `inf`. The patch adds `int(self.progress)`.
Real `_collect_stderr` → real `feeding()`, one "evil" and one "good" qube (`t_nan_e2e.py`):

```
== upstream
'nan' -> feeding() completed | lines: 20 | last good line: good done success
'inf' -> feeding() completed | lines: 20 | last good line: good done success
== patched
'nan' -> feeding() CRASHED: ValueError: cannot convert float NaN to integer | last good line: good updating 50.0
'inf' -> feeding() CRASHED: OverflowError: cannot convert float infinity to integer
'x -Infinity' -> feeding() CRASHED: OverflowError ...
```

`feeding()` catches only `queue.Empty`, so the exception leaves `UpdateManager.run()`. With the patch, one
qube in the batch that writes `nan` on stderr aborts the run for every other qube in it. That is new
dom0-side fragility on untrusted input, and it affects delivery of updates, so the patch must not go out
as is. Tier: source-bound test of dom0 code on AWS, not a live lab run.

Fix: validate once in `_collect_stderr` (`math.isfinite`, clamp to 0..100) and keep the print-on-change logic.

**Side observation, upstream today (not caused by the patch).** The GUI's `handle_err_line` catches only
`ValueError`. Running its real source text with GLib stubbed (`t_gui_inf.py`):

```
b'evil updating nan\n' -> handled
b'evil updating inf\n' -> UNCAUGHT OverflowError cannot convert float infinity to integer
```

Upstream `qubes-vm-update` does print `<qube> updating inf` for such input (see the upstream run above). What
the GUI does after the reader coroutine dies was not run; no security impact demonstrated. The same
validation in `_collect_stderr` fixes it.

Tests: 43 passed in both trees; the 2 failures are from my partial copy (no `dom0-updates/` directory).

## 4. Backup buffering — CONFIRMED-WITH-CORRECTIONS

Source claims hold: no `drain()` (`:1017`), `mkdtemp()` in `/tmp` (`:842`), `Queue(10)` (`:916`). Lab dom0:
`PrivateTmp=no`, `/tmp` is tmpfs (1.9G). The 1.2 GiB bound is 10 queued + 1 sending + 1 finished-but-blocked.

**Format, parameters, authentication.** The diff does not change the scrypt command line, the passphrase
string, chunk names or order. Re-run by me:

- `check_split.py`: same chunk names and contents for all seven sizes in both trees, no stray files.
- `qubes.tests.backup` + `qubes.tests.tarwriter`: 18 OK in both trees.
- New error-path test (`t_split_err.py`): scrypt dying mid-chunk raises `QubesException` and the failed chunk
  is not queued, in both trees; cancelling mid-stream leaves no process and the same files as upstream.
- "One derivation at a time" follows from the code: the next scrypt starts only after the current one has
  read more than buffer limit + pipe capacity, and scrypt reads input only after its key derivation.

Restore side is untouched; it queues a chunk for extraction only after `scrypt dec` returns 0 (`restore.py:1242-1256, 1584`).

**Corrections**

1. **Undisclosed cost.** A pre-started scrypt is thrown away at the end of every stream whose last chunk is
   larger than about 17 MiB. `check_split.py` shows it: `size=3145727 ... scrypt_started=2` patched against
   `1` upstream. In a real backup that is up to one extra key derivation of CPU, and its memory, per volume.
2. **"Run time is the same within noise" is not established.** Single runs; both compressible cases are
   slower (38.5 → 40.2 s, 13.7 → 14.9 s, +4% and +9%).
3. **"No weaker parameters" cannot be promised by this patch**, because every chunk still self-calibrates,
   as today. I found no evidence it gets worse: with one and two busy loops pinned to the same core,
   `scrypt enc -v -M 512MiB` chose N=524288, r=8, p=4 in all five runs.
4. **Retraction.** Reflected correctly: Finding 4 claims memory only, `RESULTS.txt` carries the retraction,
   and the 25 → 14-16 s figure in Finding 2(b) is the separate two-derivation replica.

## 5. Update check in every qube — observation CONFIRMED, proposal DOWNGRADED

**Confirmed.** dom0 writes only `TemplateVM`, `ProxyVM`, `NetVM` or `AppVM` (`r3compatibility.py:50-59`, the
only writer of `/qubes-vm-type`), so `DispVM)` in `qubes-sysinit.sh:37` never matches. Real hardware, this
disposable: `/qubes-vm-type=AppVM`, `/qubes-vm-persistence=none`, `/run/qubes-service/qubes-update-check`
present, last run `CPUUsageNSec=3231071000`, `MemoryPeak=294219776`. That is one sample; `MemoryPeak` includes
page cache, and "qmemman balloons the qube up" was not shown.

**Can the suppression hide a security update notification?** Not on the default storage drivers:

- It applies only while the template already has `updates-available`, which is the notification.
- Only the template's own report clears the flag (`misc.py:154-157`). After a template run, running qubes
  are outdated on LVM and reflink (`lvm.py:709-718`, `reflink.py:245-253`), and dom0 already drops their
  hints (`misc.py:167-168`).
- Standalones are not template-based and keep checking. A disposable resolves to its own template chain.
- A qube cannot have different repositories from its template unless the user persists them, and then it can only add hints.

**What the report misses**

1. **The decision is frozen for the qube's lifetime.** The agent reads `/qubes-service/` only at boot
   (`qubes-sysinit.sh:72-82`). On the `file` driver `is_outdated()` is always False (`file.py:293-294`), and
   the flag can also be cleared by hand. In those cases a long-running qube started while the flag was set
   never checks again until restart; today it re-checks every 2 days. For a template whose only qube is a
   service qube (whonix-gateway and sys-whonix), the notification is then delayed until a restart.
2. **"dom0 reads only its own feature data" is inaccurate.** Any qube may set the flag on its template:
   `qubes.NotifyUpdates * @anyvm dom0 allow` (`90-default.policy:45`). With the proposal that value changes
   the service configuration of sibling qubes started later. That is a new, slow, one-way qube → dom0 → qube
   signal. The brief's invariant 1 ("no new cross-qube channel") rules it out unless maintainers accept it.
3. Not prototyped, and the saving rests on one sample.

## 6. Restore decrypts one chunk at a time — observation CONFIRMED, proposal DOWNGRADED

The sequential decrypt is as described, and authentication before use holds today.

The proposed guard ("only when MemAvailable is more than twice the key-derivation memory, which the backup
set") rests on data that is not authenticated yet. `scrypt dec -f` takes N, r, p from the chunk header before
it can check the passphrase HMAC. With real scrypt 1.3.2 on AWS, after changing logN and p in the header and
recomputing the unkeyed checksum (`t_scrypt_hdr.sh`):

```
tampered header, dec -f:   Parameters used: N = 1048576; r = 8; p = 2;  ... at least 1.0 GB of memory.
                           scrypt: Passphrase is incorrect      wall=3.99s maxrss=1051496kB
tampered header, no -f, -M 64MiB:  scrypt: Decrypting file would require too much memory
```

So whoever stores the backup chooses the memory and time of each `scrypt dec -f` in dom0. That exists today
with one process; two in flight doubles it. A real memory gate would have to parse the scrypt header of
untrusted chunks in dom0 (new parsing, against invariant 1) or drop `-f` in favour of explicit limits (a
behaviour change). "Memory is the only cost" is therefore incomplete. This is a statement about the proposal;
I demonstrated no impact beyond a restore that fails.

## 7. Sparse-map fast path — CONFIRMED

The fast path yields exactly what the per-block loop yields for an all-zero buffer. `t_sparse.py`: maps
identical in 300 random cases, including data and zero runs straddling `BUF_SIZE`. Impact is low, as the
report says.

## "Checked, no problem found" list

Spot-checked `qubes-dom0-update:310-319, 428`, `qui/tray/updates.py:106` and
`upgrades-installed-check:33,42`: as described. Not otherwise verified.
