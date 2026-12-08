# Adversarial verification of `notes/gui.md` (area `gui`, verifier tag `fable`)

Verifier: `anthropic/claude-fable-5-2`, 2026-12-08 04:50–05:25 UTC. Goal: refute or downgrade.
My files: `aws:/srv/qubes-lab/runs/perf-broad-20261208/verify-gui-fable/` (1.1 MB; tests, mock sources, results).

## Read this first

1. **The shared Qubes lab VM is down, and my live re-check of finding 1 is incomplete.** At 05:15:06 UTC the AWS
   host OOM killer killed the lab's QEMU process. The cause was another session's runaway
   `pytest qubes/tests/qmemman.py` (cwd `/dev/shm/fable-r3/mut`), which grew to 41 GB. It was not one of my
   processes. Details: `notes/INCIDENT-lab-vm-oom-killed-20261208-0515.md`. I did not restart the lab.
   - My two **stock-driver** control runs completed. The **patched-driver** run had just started and produced no
     output. I have **no live result for the patched driver**.
   - My throwaway qube **`pb-verify-gui-1` still exists** in the lab image and must be removed after the next boot:
     `qvm-remove -f pb-verify-gui-1`. Nothing persistent was changed inside it or in the template.
2. No finding is refuted. Findings 1, 2, 3 and 5 need corrections; finding 4 stands as written.
3. All three patches apply cleanly. The patched files are identical on `release4.3` and `main`
   (`dummy_driver.c`, `qubes.c`, `gui-common/txrx-vchan.c`, `gui-daemon/trayicon.c`, `handle_motion`), so the
   findings apply to Qubes 4.3 as shipped. On `release4.3` the `vmside.c` line numbers differ (for example
   `XGetWindowAttributes` in `handle_motion` is at line 2074, not 2322).

## Verdicts

| # | Finding | Verdict | Evidence tier after my checks |
|---|---|---|---|
| 1 | Every pixmap is grant-allocated; grant only window backing pixmaps | **CONFIRMED-WITH-CORRECTIONS** | Source proof of the "only backing pixmaps are dumped" property (complete for xorg-server 21.1.26); real-hardware numbers reproduced; reporter's lab A/B and one-window end-to-end run not re-run; my patched live run did not happen |
| 2 | Motion: two round trips per `MSG_MOTION` (proposal) | **CONFIRMED-WITH-CORRECTIONS** | Source confirmed; per-event wakeup ratio rests on one real-hardware sample and is not supported by the lab file |
| 3 | dom0 flush with non-blocking `libvchan_write()` | **CONFIRMED-WITH-CORRECTIONS** | Source confirmed; patch checked with a model test (mock libxenvchan); one behaviour change the report missed; still not live-tested |
| 4 | Damage coalescing not worth it | **CONFIRMED** | Source and arithmetic re-checked |
| 5 | Tray tint lookup table and upload of the damaged area only | **CONFIRMED-WITH-CORRECTIONS** (minor) | Byte-identical output now shown through the real stock and patched `trayicon.c` against a mock X server; still not live-tested |
| 6 | Minor 1 s poll timeouts | Not re-measured; code as described | Source only |

---

## Finding 1 — CONFIRMED-WITH-CORRECTIONS

### What I confirmed

**The code does what the report says.** `qubes_create_pixmap()` (`dummy_driver.c:895-941`) grant-allocates every
non-zero-size pixmap with `xengntshr_share_pages(..., writable = 0)` (`:880-884`). Linux `drivers/xen/gntalloc.c`
(v6.18) allocates one `kzalloc` bookkeeping struct and one `alloc_page(GFP_KERNEL|__GFP_ZERO)` per page
(`:131`, `:140`) and hands out a per-file offset that only grows (`:301-302`).

**Every pixmap that can reach the dump path is a composite backing pixmap or is not granted at all.** Checked
against xorg-server 21.1.26, the version in both the lab qube and the real machine
(`xorg-x11-server-Xorg-21.1.26-1.fc44`):

- `CREATE_PIXMAP_USAGE_BACKING_PIXMAP` has exactly one user in the whole server: `compNewPixmap()`
  (`composite/compalloc.c:538-539`).
- The only consumer of the grant references is `dump_window_grant_refs()`
  (`xf86-input-mfndev/src/qubes.c:594-680`), which reads `GetWindowPixmap()` of a realized window.
- A window's pixmap can only be changed by these callers of `SetWindowPixmap`:

| Path | Where | Pixmap the window gets | Granted before / after the patch |
|---|---|---|---|
| Redirect (agent's `RedirectSubwindows` on root, `vmside.c:3047`), manual or automatic | `compalloc.c:607,620` | new backing pixmap, hint 2 | yes / yes |
| Resize, border change | `compalloc.c:689,693` (`compReallocPixmap`) | new backing pixmap, hint 2 | yes / yes |
| Depth 32 (ARGB) window on a depth 24 parent | implicit redirect → same `compAllocPixmap` | new backing pixmap at depth 32, hint 2 | yes / yes |
| Override-redirect windows | no special path; they are root children | backing pixmap | yes / yes |
| Shaped windows | shape does not touch the pixmap | backing pixmap | yes / yes |
| Tray icon reparented into the agent's embedder (`vmside.c:1713-1731`) | `compwindow.c:471,585` | the embedder's backing pixmap, or its own if the depth differs | yes / yes |
| Unredirect (agent gone) | `compalloc.c:641-661`, `compwindow.c:179,617` | parent's pixmap = screen pixmap | no / no |
| Screen pixmap, xrandr resize | `mi/miscrinit.c:165` (size 0), `dummy_driver.c:402-461` (`ModifyPixmapHeader` on malloc memory) | plain memory since PR #233 | no / no |
| Present | `present/present.c:122`, only from flip code | never happens: the driver registers no Present screen info (`present_scmd.c:84-92`), and flips also require the window to use the screen pixmap (`:94-99`) | — |
| XShm pixmaps | `Xext/shm.c:1038` creates them with size 0 | first `if` in `qubes_create_pixmap`, unchanged | no / no |
| Client pixmaps, GLX/Present/XShm images copied into a window | `CopyArea`/`PutImage` into the backing pixmap | the backing pixmap itself is unchanged | yes / yes |

- Nothing wraps `CreatePixmap` after the driver installs its hook (`dummy_driver.c:1170`), so the hint arrives
  unmodified. (The VGA arbiter wrapper passes it through and is inactive in a qube.)
- Only two places read the pixmap private: the dump (`qubes.c:623`) and destroy (`dummy_driver.c:1021`).

So the set of pixmaps that can be sent to dom0 is the same before and after the patch.

**Failure behaviour if a non-granted pixmap ever reached the dump path** (same code path as today's screen-pixmap
case):

- The driver logs `can't dump window without grant table allocation` and replies with length 0 **before**
  `xf86_qubes_pixmap_add_to_list()` (`qubes.c:623-629`), so no reference is taken and nothing leaks.
- The agent logs `Failed to get window dump` and returns before `malloc` and before writing anything to the vchan
  (`vmside.c:688-692`). dom0 receives no message at all, so `qubes-guid` sees nothing new. The window would simply
  not be drawn.
- The destroy path already handles pixmaps without grants (`dummy_driver.c:1021-1024`).

**Security.** Confirmed: the grants issued with the patch are a strict subset of today's grants, all read-only, and
no dom0 code changes. No new parsing in dom0. This is hardening only; no security impact is demonstrated or claimed.

**Real-hardware numbers reproduced independently** on `disp4869` (read-only `/proc/804`), 05:00 UTC:

```
age 719867 s  utime 70107.68 s  stime 32402.21 s  cpu 14.24 %  kernel share 31.6 %
max gntalloc offset 100655807365120 = 100.66 TB  ->  139.8 MB/s, 34137 pages/s
maps 682, pages 5117, [(1, 675), (16, 3), (464, 2), (3463, 1), (3, 1)]
```

Regression recomputed from `rt-samples.txt` + `rt-samples2.txt` (75 rows): `sys% = 0.437 + 0.0409·MB/s`, R² = 0.960;
`usr% = −0.062 + 0.0753·MB/s`, R² = 0.979. Matches the report.

Lab A/B arithmetic: stock 2.75 % + 1.6 % = 4.35 %, patched 2.4 % + 0.1 % = 2.5 %, so −42.5 %; kernel −93.75 %.
Correct. Note the resolution: 0.1 % over 40 s is 4 clock ticks.

In 8.3 days of real use the stock Xorg log on the real machine has 0 lines of
`can't dump window without grant table allocation` (and 9 of `can't dump not realized window`).

The HW42 quote is real (PR #233, comment of 2025-06-11). It was said about the framebuffer.

### Corrections

1. **Wrong statement in the security argument: non-window pixmaps ARE still zeroed.** The report says they "are no
   longer pre-zeroed ... as in stock Xorg". `AllocatePixmap()` uses `calloc` (`dix/pixmap.c:119`) since the 2020
   fix for ZDI-11426; I checked tags 1.20.11, 21.1.7, 21.1.16, 21.1.20 and 21.1.26. The security argument gets
   simpler (no stale data at all), but see the next point.
2. **The microbenchmark's "with the fix" baseline is too optimistic.** It uses `malloc`+`free` (0.002 ms). The real
   path is `calloc`. Measured on the same real machine, 13.4 MB:

   ```
   malloc+free        0.002 ms     calloc+free        0.55–1.18 ms
   malloc+write+free  0.68–0.78 ms calloc+write+free  1.5–2.0 ms
   ```

   The saving per 13.4 MB frame is therefore about **3.5–5.2 ms**, not 4.4–5.3 ms. Part of the zeroing cost moves
   from kernel time to user time instead of disappearing. The lab A/B already includes this, because it ran the
   real patched driver.
3. **"Full-window 4K frames (33 MB) are still freshly mmap'ed" is wrong.** 3840×2160×4 = 33,177,600 bytes, below
   glibc's 32 MiB (33,554,432 bytes) threshold. With 8,100 pages on the real machine: 0 page faults per iteration
   after warm-up.
4. **The headline numbers describe an unusual qube, not a typical desktop.** `disp4869` runs terminal TUIs that
   repaint a 2560×1385 window all day (about 10 full frames per second on average for 8.3 days). The per-MB cost
   holds for any GTK3 repaint; the "4.5 % of a CPU on average" does not transfer to a normal desktop.
5. **"11–14 % ... as observed" is an extrapolation.** The highest observed kernel share is 12.0 % at 277 MB/s;
   347 MB/s (25 full frames per second) was never observed.
6. **There is no real-hardware A/B.** The real-hardware saving is a projection from a correlation, a microbenchmark
   and a lab A/B. Also, churn is a proxy for frame rate (user time correlates even better, R² 0.98), and the
   regression slope (0.41 ms of kernel time per MB) is about 1.8 times the microbenchmark's kernel cost
   (2.9–3.1 ms per 13.4 MB = 0.22 ms/MB). The TLB-shootdown explanation for the gap is a guess, not measured.
7. **"Read-only /proc, nothing attached" is not exact.** `sampler2.py` reads `/proc/<agent>/mem` (the vchan ring
   page; read-only, but it is the ptrace-class interface). `gntbench.py` granted pages to domain 0 from the user's
   real qube. Both are harmless, but they are not plain `/proc` reads.
8. **End-to-end evidence is thin.** The reporter's patched end-to-end run shows one plain depth-24 terminal window,
   with the same image hash four times, so it shows the first dump works, not updates. Tray icons, ARGB windows,
   override-redirect windows and resizes have **not** been shown live with the patched driver by anyone. My run
   that covered them was cut off (see below). Run the openQA GUI tests before proposing this upstream.
9. **Open PR to mention:** QubesOS/qubes-gui-agent-linux#277 ("Follow GUI domain changes without restarting the
   qube", open, updated 2026-11-25) adds a list of all pixmaps and re-shares them. It touches the same function
   and would conflict; with this patch it would have far fewer pixmaps to re-share.

### My live re-check (lab only; INCOMPLETE)

Files: `verify-gui-fable/live/` (`wins.py`, `tray.py`, `d0check.py`, `runvariant.sh`, `results-live.txt`, both
driver builds).

- I built stock and patched drivers from `2ff799a` against the exact Fedora 44 headers
  (`xorg-x11-server-devel-21.1.26-1.fc44`). The undefined-symbol set of my build equals that of the installed
  4.3.21 driver on real hardware (97 symbols). sha256: stock `baa8202c…`, patched `68364257…`.
- The test client creates: a normal window (map, resize, unmap/map, client pixmap copied in), an ARGB depth-32
  window (resized), an override-redirect window (resized), a shaped window, an XEMBED tray icon; then
  xfce4-terminal, glxgears and `xrandr --fb`. dom0 reads back the pixels it displays.
- **Stock results (two runs, installed driver and my rebuilt stock driver):** all windows showed the expected
  colours in dom0, 0 dump errors in the Xorg and agent logs. Example (rebuilt stock):

  ```
  240x140 or=1 (8,8)=cc8800 (120,70)=cc8800 (232,132)=cc8800      override-redirect, resized
  240x160 or=0 (8,8)=9933cc (120,80)=9933cc                       shaped
  300x220 or=0 (8,8)=2266cc (150,110)=2266cc (292,212)=2266cc     ARGB depth 32, resized
  520x340 or=0 (8,8)=11aa33 (260,170)=11aa33 (512,332)=11aa33     normal, resized and remapped
  200x200 or=0 (100,100)=c11800                                   glxgears
  granted mappings: 76, pages 1150, by size [(1, 68), (2, 1), (16, 1), (33, 1), (38, 1), (40, 1), (65, 1), (173, 1), (715, 1)]
  ```

- **Patched driver: started at 05:13:08 UTC, no output; the lab VM was killed at 05:15:06 UTC.** Not tested.
- Weakness of my own control: my raw XEMBED icon was black in dom0 even with the stock driver, so the tray path
  was not shown to carry real pixels. I had added a GTK status-icon client for the next run; it never ran.

### Side observation (pre-existing, not caused by the patch; source reading only, no security impact demonstrated)

`dump_window_grant_refs()` calls `xf86_qubes_pixmap_add_to_list(priv)` (`qubes.c:629`) before the size check
(`:636-645`). For an oversized window it then replies with length 0, the agent sends no `MSG_WINDOW_DUMP`, dom0
sends no ACK, and that list entry is never matched. This looks like a qube-local reference leak. Not tested.

---

## Finding 2 — CONFIRMED-WITH-CORRECTIONS (proposal)

**Confirmed from source.** `handle_motion` calls `XGetWindowAttributes` (`vmside.c:2322`; `release4.3:2074`) and
then `feed_xdriver('M')`, which blocks on a one-byte reply (`:658-675`). dom0 selects `PointerMotionMask`
(`xside.c:389-393`) and forwards every MotionNotify (`:2502-2516`). Qube only; dom0 is not touched.

**Corrections.**

1. **The lab file does not support "3–4 qube wakeups per motion event".** `evidence/qsu.out`, during 100 Hz
   injected motion: agent 73.5 wakeups/s, qube Xorg 105.2 wakeups/s. That is 0.74 and 1.05 per injected event.
   The 3.4 and 4.4 figures come from **one** 6-second real-hardware sample, where "mouse motion" is inferred from
   an interrupt counter, not observed.
2. **Unexplained lab anomaly, not mentioned in the report:** the same file shows `agent_evtchn_irq/s = 0.1`
   during the motion phase, while the real-hardware sample uses that counter as "dom0→qube events" (106/s). The
   lab therefore does not corroborate that reading. The number of `MSG_MOTION` messages actually delivered in the
   lab run was not measured.
3. **The proposed mitigation for stale positions is not sufficient.** "Drain pending ConfigureNotify first" only
   sees events that have already arrived; `XPending` cannot see events still in transit without a round trip. A
   stale position for one motion event remains possible. It is qube-local and self-corrects on the next event.
4. `XGetWindowAttributes` also acts as an existence check, and it is used when the window is not in the agent's
   list (`wd == NULL`). A cache needs a fallback to the round trip for that case.
5. The saving (one of about three blocking steps per event, "about 1 % CPU class") is an estimate; nothing was
   prototyped or measured.

---

## Finding 3 — CONFIRMED-WITH-CORRECTIONS

**Mechanism confirmed.** `libxenvchan_buffer_space()` always arms `VCHAN_NOTIFY_READ` (Xen stable-4.19
`tools/libs/vchan/io.c:190-197`); the peer's `do_recv` then signals (`:302-305`). The daemon calls it for every
message and on every main-loop pass (`gui-common/txrx-vchan.c:77`, `:113`). A non-blocking `libxenvchan_write()`
arms the notification only when the data does not fit (`:175-188`, `:274-281`).

**Patch correctness.**

- *Partial writes:* a non-blocking write sends the prefix that fits and returns the count; the patch subtracts
  exactly that. A return of 0 (ring full) leaves the queue untouched.
- *Ordering:* everything is appended to the double buffer first and written from its head.
- *Ring full / lost wakeup:* data stays queued only when `size > avail`, and in that case the notification is armed
  before the space is re-read (`io.c:181-187`), so the agent's next read wakes dom0.
- *dom0 input handling:* nothing read, parsed or validated changes. The timing-obfuscation event buffer
  (`ebuf_*`, `xside.c:5407-5412`) is not affected: messages are written at the same moments.
- *Small robustness gain:* the stock code does a **blocking** write after asking for the free space. A malicious
  agent can change the shared ring index in between and make that write wait inside libxenvchan. The patched
  code never blocks there.
- The daemon is the vchan *client* (`libvchan_client_init`, `xside.c:5328`), created synchronously, so the
  `abort()` in `libvchan_set_blocking()` for an unconnected handle is not reachable.

**Model test** (`verify-gui-fable/vchantest/`, real `txrx-vchan.c` + `double-buffer.c` against a mock of the
libxenvchan write side; `-Wall -Wextra -Werror -fsanitize=address,undefined`; this is a model, not a live test):

```
stock,   light:     msgs=100000 identical_stream=yes lost_wakeup_states=0 notify_armed=100001 evtchn_from_agent=100000
patched, light:     msgs=100000 identical_stream=yes lost_wakeup_states=0 notify_armed=0      evtchn_from_agent=0
stock,   congested: msgs=150241 identical_stream=yes lost_wakeup_states=0 notify_armed=94456  partial_writes=0
patched, congested: msgs=150241 identical_stream=yes lost_wakeup_states=0 notify_armed=59263  partial_writes=255712
```

(4 seeds × 300,000 steps for the congested case; all identical byte streams, 0 lost-wakeup states.) The patched
file also compiles with `-Wall -Wextra -Werror` against the real qubes-core-vchan-xen `libvchan.h`.

**Corrections.**

1. **One behaviour change the report missed** ("nothing else changes" is not exact). If the agent side is closed
   while the ring is full and dom0 still has queued data, stock `write_data()` returns and the main loop then runs
   `vchan_at_eof` = `restart_guid` (re-exec and reconnect). The patched code exits inside `write_data()` instead:

   ```
   == stock    -> write_data() returned; poll() path would call vchan_at_eof (restart_guid)
   == patched  EOF
               -> process EXITED inside write_data() (vchan_at_eof/restart_guid not reached)
   ```

   Stock already exits the same way when the ring is *not* full, so this is an existing class of behaviour made
   slightly more frequent, not a new one. It is availability of that one qube's GUI only. Simple fix: when the
   write returns −1 and the vchan is closed, return and let the poll path handle EOF.
2. **The saving is not measured.** "137 event-channel reads/s" is all `read()` calls of `qubes-guid` during the
   motion run; how many of them are the wasted notifications was derived from the source, not separated by
   measurement. Call it "source + lab count".
3. **Still not live-tested.** Before upstreaming it needs a live run: large clipboard paste into a qube, agent
   restart, paused qube.

---

## Finding 4 — CONFIRMED

- Raw-level damage reports one event per rectangle of each request's region (`damageext.c:141-144`); subtract is
  skipped at the raw level (`:416`); `damage.c:1941-1944` accumulates and reports per request.
- `gen.out` against `qs.out`: 186 frames / 20 s → 9 msg/s; 86 frames with 50 rectangles each → 5 msg/s; 36 frames
  with 200 rectangles each → 1 msg/s. One message per frame, as stated.
- 0.2 % + 0.4 % + 0.2 % of a CPU at 95 msg/s = 84 µs per message (lab only), as stated.
- A message for an unknown window makes `qubes-guid` exit (`xside.c:4265-4271`), so the ordering rule in the
  "safe design" is right.

The recommendation not to prioritise coalescing is sound.

---

## Finding 5 — CONFIRMED-WITH-CORRECTIONS (minor)

**Lookup table is exact.** `rgb_to_hls` computes lightness from the largest and smallest channel only
(`trayicon.c:161-164`); the table entry is built with the same two functions from a colour with the same minimum
and maximum, and only entries with min ≤ max are read. `tint_h`/`tint_s` are written only in `init_tray_tint()`,
which is called once (`xside.c:723`) and resets the table; a restart is an `execv`, so the table cannot go stale.
The white-pixel option is applied before the lookup, as before.

**Upload of the damaged area only is correct.** `do_shm_update()` clamps the rectangle to the window and to the
image before the call (`xside.c:2588-2594`, `2695-2701`) and calls the tint function only for `w > 0 && h > 0`
(`:2755`). So the source rectangle is always inside the shared image, including damage reported outside the icon
and partial updates. As before, pixels are copied once from the shared segment into a private pixmap and the tint
is applied to that private copy; there is no second read of qube-controlled memory.

**My test** (`verify-gui-fable/tinttest/`): the **real** stock and patched `trayicon.c`, unmodified, linked against
a mock X server that enforces the request bounds and records every window pixel written.

```
stock,   partial updates: calls=134400 window_hash=0da5294313f5adf5 put_pixels=30898641  uploaded_pixels=142676412 xerrors=0
patched, partial updates: calls=134400 window_hash=0da5294313f5adf5 put_pixels=30898641  uploaded_pixels=30898641  xerrors=0
stock,   all colours:     calls=6776   window_hash=8b1c96dd84d6f764 put_pixels=940990322 xerrors=0 pixmap_leaks=0
patched, all colours:     calls=6776   window_hash=8b1c96dd84d6f764 put_pixels=940990322 xerrors=0 pixmap_leaks=0
mutant (table index off by one):       window_hash=df44943fea33dcf9   <- detected
mutant (upload from 0,0 not x,y):      window_hash=7261583f37b1eba5   <- detected
```

"All colours" is every 24-bit colour × 14 label colours (the 8 Qubes labels plus 6 others) × saturation option ×
white-pixel option = 939,524,096 pixels through `tint_tray_and_update()` itself. I also re-ran the reporter's
`tint_eq.c`: 671,088,640 pixels, 0 mismatches.

**Corrections.**

1. The reporter's proof is a standalone model (the functions are copied into the test); it does not exercise the
   patched file. The claim holds, and is now shown through the real file, but the tier in the report should read
   "model".
2. The changed X requests are still not live-tested (mock X server only).
3. The benefit is tiny and unmeasured (animated tray icons only). Lowest priority of the three patches.

---

## What I did not verify

- Any live behaviour of the patched driver (finding 1), of the patched daemon (findings 3 and 5).
- The reporter's lab A/B and end-to-end runs: I checked their files and arithmetic, not the runs.
- Whether dom0 and template packages in the lab were current (`latest` + `security-testing`): not checked before
  the lab went down.
- Qt, Firefox and Chromium under finding 1 (the report also marks this unverified).
- Finding 6 beyond reading the code.
