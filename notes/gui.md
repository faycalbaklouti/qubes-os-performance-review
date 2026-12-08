# Area `gui`: CPU, wakeup and latency cost of the Qubes GUI path

Scope: qube side (Xorg with the `dummyqbs` driver, `qubes-gui` agent, icon-sender), protocol
(qubes-gui-common), dom0 side (`qubes-guid`, shmoverride in dom0 Xorg, icon-receiver, tray tinting,
borders) and xfwm4 with Qubes patches.

Code: current upstream from `notes/upstream-commits.txt` — qubes-gui-agent-linux `2ff799a`,
qubes-gui-daemon `4d8c251`, qubes-gui-common `f8237f6`, qubes-linux-utils `caf6beb`,
qubes-desktop-linux-xfce4-xfwm4 `4ff19c6`. External code I cite: Xen `tools/libs/vchan/io.c`
(stable-4.19), libX11 `src/xcb_io.c` (1.8.10; dom0 has 1.8.11), xorg-server 21.1.13.

Everything referenced here (scripts, raw outputs, patches) is in
`aws:/srv/qubes-lab/runs/perf-broad-20261208/gui/` (`evidence/`, `patches/`; 300 KB).
The throwaway qube `pb-gui-1` was removed and my dom0 `/tmp` files were deleted.

## Evidence tiers used

- **Real hardware**: read-only `/proc` of this disposable qube (`disp4869`) on the user's real
  Qubes OS 4.3 machine (Fedora 44, gui-agent 4.3.21; Xorg PID 804 has been running for 8.3 days;
  terminal TUIs render continuously). No debugger, no strace, nothing attached to GUI processes.
  I also ran one small microbenchmark in a separate process on this qube.
- **Lab**: nested Qubes OS 4.3.2 (Xen inside KVM). The host was heavily overloaded during my runs
  (16 host CPUs; every qube showed 80–115 % in xentop; root qrexec calls took up to 2 minutes).
  I use lab **counts** and **A/B comparisons in the same run**. Absolute lab CPU % is lab only.
- **Source** and **microbenchmark** are labelled where used.

## The answer to the lead in one paragraph

The lead (qube Xorg about 30 % CPU and about 450 agent wakeups/s while a terminal renders) is two
separate effects.

1. **Most of the Xorg CPU is not the GUI protocol.** The qube's X driver allocates **every** pixmap
   as Xen grant pages shared with the GUI domain. GTK3 creates and frees one temporary pixmap the
   size of the repainted area on **every frame**. So every frame allocates, zeroes, grants, maps,
   unmaps and revokes the whole frame. On this real machine the qube's Xorg pushed **100.6 TB**
   through gntalloc in 8.3 days (140 MB/s on average, up to 277 MB/s). Kernel time is 32 % of its
   CPU and follows that churn almost exactly (R² = 0.96).
2. **The wakeups come from input, not from damage.** A GTK3 terminal that renders continuously
   sends only 1–28 `MSG_SHMIMAGE`/s: about one message per frame and 1.0–1.25 messages per agent
   wakeup. The episodes with 350–450 wakeups/s line up with about 100 dom0→qube events/s (mouse
   motion). Each `MSG_MOTION` costs the agent two synchronous X round trips. In dom0 it also causes
   a needless `qubes-guid` wakeup, because the daemon always asks for vchan "data consumed"
   notifications.

Merging damage rectangles would save almost nothing for common workloads: the X server already
merges multi-rectangle requests, and toolkits present once per frame.

## Ranked findings

| # | Finding | Where (file:line) | Evidence tier and numbers | Typical-desktop impact | Minimal fix | Security |
|---|---|---|---|---|---|---|
| 1 | Every pixmap (glyphs, scratch pixmaps, client pixmaps, GTK's per-frame double buffer) is grant-allocated; each create/destroy allocates, zeroes, grants, maps, unmaps and revokes pages | qubes-gui-agent-linux `xf86-video-dummy/src/dummy_driver.c:895-941` (`qubes_create_pixmap`), `863-893`, `961-973`, `1013-1037`, `1170` | **Real hardware**: 100.6 TB churn in 8.3 days; 14–277 MB/s live; Xorg kernel time = 0.43 % + 0.041 %·MB/s (R² 0.96). **Real-hardware microbenchmark**: +4.4–5.3 ms per 13.4 MB frame. **Lab A/B** (same work): Xorg CPU −42 %, kernel −94 %, gntalloc churn 55 MB/s → 0; end-to-end display through dom0 verified | Any GTK2/GTK3 repaint: about 0.3–0.4 ms extra qube-Xorg CPU per MB repainted. This qube: 4.5 % of a CPU on average, 11–14 % during heavy output. Glyphs each pin one 4 KiB granted page | Grant only `CREATE_PIXMAP_USAGE_BACKING_PIXMAP` pixmaps (window contents); all others use `fbCreatePixmap()`. 11-line patch, live-tested in the lab | Qube only. Fewer pages granted to the GUI domain. dom0 and its validation unchanged |
| 2 | Pointer motion: two synchronous X round trips in the agent per `MSG_MOTION`; dom0 forwards every MotionNotify (no compression) | agent `gui-agent/vmside.c:2303-2331` (`XGetWindowAttributes` at 2322), `658-675` (`feed_xdriver` blocks on an ack); daemon `gui-daemon/xside.c:390-393`, `2502-2516` | **Real hardware**: input episode with 106 dom0→qube events/s: agent 362 wakeups/s, qube Xorg 463/s, damage only 7 msg/s. **Lab** (100 Hz XTEST motion): agent 2→74, qube Xorg 2→105, dom0 qubes-guid 2→235, dom0 Xorg 5→151 wakeups/s | About 3–4 qube wakeups per motion event (125–1000 Hz mice) on the qube under the pointer; about 1 % CPU class | Cache each top-level window's position in the agent (from CreateNotify/ConfigureNotify and its own moves) instead of `XGetWindowAttributes`. Not prototyped | Qube only |
| 3 | dom0 always asks the agent for "data consumed" vchan notifications, so every dom0→qube message costs one extra event-channel notification and one `qubes-guid` wakeup | daemon `gui-common/txrx-vchan.c:71-85` and `:113`; Xen `tools/libs/vchan/io.c:190-197` (always arms), `:304` (agent notifies after each read) | **Source** + **lab**: during 100 Hz motion, `qubes-guid` did 137 event-channel reads/s and 235 wakeups/s for 100 X events/s | About 1 wasted dom0 wakeup + 1 hypercall per input event per qube | Flush the double buffer with a non-blocking `libvchan_write()`, which arms the notification only when the ring is full. Compile-tested, not live-tested | dom0 transport only. Nothing read, parsed or validated changes |
| 4 | Damage forwarding: RawRectangles, one 28-byte `MSG_SHMIMAGE` per damage event, no merging, two `libvchan_send` per message. dom0: one `ShmPutImage` and one `writev` per message, O(1) checks, O(n) list lookup | agent `vmside.c:383-408`, `636-637`, `1860-1874`, `3164-3174`, `gui-agent/txrx-vchan.c:46-53`; daemon `xside.c:2558-2788`, `3209-3226`, `4239-4352`, `5397-5410`, `xside.h:313-341` | **Real hardware**: 1–28 msg/s, 1.0–1.25 msg per wakeup. **Lab**: 1, 50 or 200 rectangles per frame → still 1 msg per frame; xterm about 8.5 msgs per refresh; dom0 cost about 85 µs/msg in the nested lab | Merging would save well under 0.1 % CPU for GTK, Qt, Chromium and terminals | **No change recommended.** Safe design given below in case it is ever wanted | Qube only |
| 5 | Tray-icon tinting: for every damage event, a full-icon pixmap, a full upload, a synchronous `XGetImage` and double-precision HLS per pixel | daemon `gui-daemon/trayicon.c:232-280` (also `45-129`) | **Source** + **microbenchmark** + **exhaustive equivalence test**: 24.5 → 1.1 ns/pixel; 0 mismatches over all 2^24 colours | Only animated tray icons; about 55 µs of tint math per 48×48 update plus one round trip | Upload only the damaged rectangle; per-process (min,max) lookup table. **Byte-identical.** Compile-tested | dom0. Same validation, same pixels, no new mapping |
| 6 | Minor: 1 s poll timeouts; header and body sent as two `libvchan_send` | `gui-agent/txrx-vchan.c:85-88`; `xside.h:76`, `xside.c:5414` | **Lab** idle: exactly 1 wakeup/s for the agent and 1/s for `qubes-guid` per running GUI qube | 2 wakeups/s per GUI qube | Optional | — |

No existing upstream issue or PR covers findings 1–5. I searched qubes-issues and
qubes-gui-agent-linux for gntalloc, pixmap, `CREATE_PIXMAP_USAGE`, `libvchan_buffer_space`,
motion, tray and wakeups. Related history: qubes-gui-agent-linux PR #233 removed the grant backing
of the framebuffer (FBBase) for the same reasons. The original author of the grant code said:
"Most likely I was just making sure that all pixmaps are gnt backed." PR #266 / issue #10751 is a
different pixmap leak (glamor), already fixed.

---

## 1. Every pixmap is a grant allocation (highest real-world impact)

**What the code does.** `pScreen->CreatePixmap = qubes_create_pixmap` (`dummy_driver.c:1170`). For
every pixmap with a non-zero size (`:906-907` only exempts size 0), `qubes_alloc_pixmap_private()`
calls `xengntshr_share_pages(dPtr->xgs, gui_domid, pages, refs, 0)` (`:880`). The gntalloc driver
then:

- allocates the pages zeroed, one `kzalloc` per page;
- creates one read-only grant per page for the GUI domain;
- maps the pages into Xorg.

Destroying the pixmap (`:1013-1037` → `:961-973`, `xengntshr_unshare` at `:967`) unmaps, revokes and
frees them.

**Who uses the grant references.** Only `dump_window_grant_refs()`
(`xf86-input-mfndev/src/qubes.c:594-680`). It sends the grants of `GetWindowPixmap()` for a realized
top-level window (`:621-627`), and returns an error if that pixmap has no grants. The agent redirects
all top-level windows (`vmside.c:3046-3051`). Composite gives a redirected window either:

- a backing pixmap created with `CREATE_PIXMAP_USAGE_BACKING_PIXMAP` (xserver
  `composite/compalloc.c:537-538`), or
- its parent's pixmap (`compwindow.c:129,471,585`, `compalloc.c:616,655,687`). For a top-level
  window that is the screen pixmap, which has not been grant-backed since PR #233.

So these pixmaps are granted but can never be sent to the GUI daemon:

- glyph pictures (`render/render.c:1119-1121`, `CREATE_PIXMAP_USAGE_GLYPH_PICTURE`);
- scratch pixmaps;
- every client pixmap (`ProcCreatePixmap`, hint 0).

GTK3 (cairo-xlib, default "similar surface" mode) double-buffers each paint in a new pixmap the size
of the repaint region and frees it at the end of the frame.

**Why it wastes CPU.** Every GTK3 frame pays for page allocation and zeroing, grant creation and
revocation, `vm_insert_page` mapping, `munmap` with TLB shootdown across Xorg's threads, and first
writes into cold pages. Memory reuse through malloc would avoid all of that.

**Real-hardware evidence** (`evidence/realhw-observations.txt`, `evidence/rt-samples*.txt`):

- **Cumulative churn.** gntalloc gives every allocation a file offset from a per-file counter that
  only grows (`priv->index += count*PAGE_SIZE` in Linux `drivers/xen/gntalloc.c`). That offset is
  visible in `/proc/804/maps`. Xorg's highest live offset is 100,589,631,873,024 bytes: **100.6 TB
  allocated through gntalloc in 718,695 s**, which is 140 MB/s or 34,170 pages/s on average.
- **Lifetime CPU.** Xorg used 14.2 % of a CPU on average; 32 % of that (32,315 s) was kernel time.
- **Live samples.** 74 samples of 6 s while TUIs rendered:
  - churn 14–277 MB/s; Xorg CPU 1.8–32.7 %;
  - Xorg sys % = 0.43 + 0.0409·MB/s (R² = 0.96), i.e. **0.41 ms of kernel time per MB**;
  - usr % = −0.07 + 0.0754·MB/s (R² = 0.98);
  - the short-lived mappings are 3,274 and 3,395 pages (13.4 and 13.9 MB). The terminal's own backing
    pixmap is 3,463 pages (2560×1385), so this is one window-sized temporary pixmap per frame.
- **Live mappings.** 682 gntalloc mappings, 675 of them single pages (one per glyph picture).

**Microbenchmark on the same real machine** (`evidence/gntbench.py`, 3 runs, one 3,274-page pixmap):

| Operation | gntalloc (today) | malloc (with the fix) |
|---|---|---|
| allocate + free | 3.2–3.6 ms (2.9–3.1 ms kernel) | 0.002 ms |
| allocate + write once + free | 5.5–6.7 ms | 0.9–1.4 ms |

That is **4.4–5.3 ms extra per 13.4 MB frame**. The in-situ regression gives about 5.5 ms of kernel
time per frame. Xorg is multi-threaded, so its `munmap` calls also send TLB-shootdown IPIs that the
single-threaded benchmark does not.

**Lab A/B** (`evidence/ab-results.txt`; lab only for absolute numbers):

- **Builds.** Stock and patched drivers were built from upstream source against Fedora 44
  `xorg-x11-server-devel` 21.1.26 headers. The rebuilt stock driver reproduces the installed
  behaviour (same churn, same 71–74 live mappings).
- **Same-work comparison.** Second private Xorg `:1` in the throwaway qube with a composite-redirect
  client. xfce4-terminal 160×50 redraws a full screen 4×/s; terminal CPU was identical (0.9–1.0 %).
  Alternating order, two runs each:

  | Variant | Xorg usr | Xorg sys | Xorg wakeups/s | gntalloc churn | Live granted mappings |
  |---|---|---|---|---|---|
  | stock | 2.8 / 2.7 % | 1.6 / 1.6 % | 25 / 25 | 54.8 / 54.9 MB/s | 71 |
  | patched | 2.5 / 2.3 % | 0.1 / 0.1 % | 18 / 16 | 0 | 1 (the window pixmap) |

  Result: **Xorg CPU 4.4 % → 2.5 % (−42 %), kernel −94 %, wakeups −30 %**.
- **End to end.** The patched driver was bind-mounted in the qube and `qubes-gui-agent` restarted.
  The terminal was displayed in dom0 through the normal agent → `qubes-guid` path (422 distinct
  colours in the dom0 window copy). There were no "can't dump window without grant table allocation"
  errors, 0 short-lived grant mappings, and only the window backing pixmap was granted.

**Impact on a typical desktop.** Affected: every GTK3/GTK2 repaint (terminals with VTE, Xfce
applications, file managers, editors, GTK-based mail and office front-ends). The cost is about
0.3–0.4 ms of qube-Xorg CPU per MB repainted. A maximised 2560×1440 window repainting 25×/s costs
about 11–14 % of a CPU, as observed. A blinking cursor costs almost nothing.

Expected not affected (not measured): Qt (persistent backing store with XPutImage), Chromium and
Firefox presentation, GL apps.

Memory: glyphs and temporary pixmaps stop pinning unswappable kernel pages.

**Fix** (`patches/qubes-gui-agent-linux-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch`).
In `qubes_create_pixmap()`, return `fbCreatePixmap(pScreen, width, height, depth, hint)` unless
`hint == CREATE_PIXMAP_USAGE_BACKING_PIXMAP`. The destroy path already handles pixmaps without
grants (size-0 pixmaps).

**Security argument.**

- The change is inside the qube's X server only. dom0 and `qubes-guid` are unchanged and keep
  validating everything (invariants 1 and 3).
- Window contents, the only pixmaps whose grants can reach the GUI daemon, are allocated exactly as
  before.
- All other pixmaps are no longer granted, so the GUI domain can read strictly fewer of the qube's
  pages. That matters for a sys-gui GUI domain, which today could map any of those grant references,
  including off-screen buffers and glyphs.
- Freshly allocated non-window pixmaps are no longer pre-zeroed. Stale bytes from earlier pixmaps of
  the **same** X server may appear, as in stock Xorg. X clients in one qube are not isolated from
  each other anyway, so this does not cross a Qubes boundary.

**Regression risk: low.**

- A window whose pixmap is not a backing pixmap is already rejected today; composite never assigns
  any other kind.
- With glamor (GPU passthrough), non-backing pixmaps go through `fbCreatePixmap()`. That is how
  they already work today; the change only removes the grant memory behind them.
- Residual: glibc reuses freed memory only for allocations up to 32 MiB (`M_MMAP_THRESHOLD`
  maximum). Full-window 4K frames (33 MB) are therefore still freshly `mmap`ed for each frame, but
  without the grant work.
- Should run the openQA GUI tests.

## 2. Pointer motion costs two synchronous round trips in the agent

**What the code does.**

- dom0 selects `PointerMotionMask` on every qube window (`xside.c:390-393`) and sends one
  `MSG_MOTION` per MotionNotify (`:2502-2516`): 125 Hz for a typical mouse, up to 1000 Hz for gaming
  mice.
- The agent's `handle_motion` (`vmside.c:2303-2331`):
  1. does an O(n) window lookup and reads the message body;
  2. calls `XGetWindowAttributes()` (`:2322`): one blocking round trip (GetWindowAttributes +
     GetGeometry) only to learn the window's x/y;
  3. calls `feed_xdriver('M')` (`:658-675`): writes to the input driver's socket and **blocks for a
     1-byte acknowledgement** from Xorg's input thread;
  4. then Xorg's main thread processes the injected event.

  `handle_crossing` does the same on EnterNotify (`:2361`).

**Evidence.**

- **Real hardware**: in one 6 s sample the agent's event-channel interrupts (dom0→qube messages)
  rose to 106/s while damage messages stayed at 7/s. The agent woke 362/s (3.4 per event) and Xorg
  463/s (4.4 per event). In all samples without input, agent wakeups ≈ messages ≈ 1–28/s.
- **Lab** (`evidence/qsu.out`, `evidence/dsu.out`, `evidence/motion2.out`; 2,000 XTEST motion events
  at 100 Hz over a qube xterm):
  - qube agent 2 → 74 wakeups/s;
  - qube Xorg 2 → 105 wakeups/s;
  - dom0 `qubes-guid` 2 → 235 wakeups/s;
  - dom0 Xorg 5 → 151 wakeups/s.

**Fix (qube only, not prototyped).**

- Keep each top-level window's x/y in `struct window_data` (`vmside.c:165-173`).
- Set it from CreateNotify and ConfigureNotify. The agent already receives these for every top-level
  window via `SubstructureNotifyMask` on the root (`:3052-3054`).
- Also set it when the agent moves a window itself for `MSG_CONFIGURE`.
- Use the cached position in `handle_motion` and `handle_crossing`; keep the round trip for docked
  icons (embeder).
- Saves about 1 agent and 1 Xorg wakeup per motion event (about 30 % of the motion cost).

Not recommended without maintainer agreement:

- dropping the acknowledgement for `'M'` (a protocol change between the agent and the qube's input
  driver);
- motion compression in the agent or in dom0 (fewer intermediate points for drawing applications).

**Security.** Qube only. The qube injects pointer events at positions computed from its own window
geometry, as today. dom0 is untouched.

**Regression risk.** The position can be stale for one event if an application moves its own window
and motion is handled before the agent processes the ConfigureNotify. The agent's loop handles one X
event, then all pending vchan messages, so pending ConfigureNotify events must be drained first.

## 3. dom0 asks for a "data consumed" notification for every message it sends

**What the code does.**

- `write_data()` (`gui-common/txrx-vchan.c:71-85`) calls `libvchan_buffer_space()` for every message
  dom0 sends. It also runs on every main-loop iteration through `write_data(vchan, NULL, 0)` in
  `wait_for_vchan_or_argfd_once()` (`:113`).
- In libxenvchan, `libxenvchan_buffer_space()` **always** requests `VCHAN_NOTIFY_READ`
  (Xen `tools/libs/vchan/io.c:190-197`).
- So after the agent reads any message (`do_recv`, `io.c:304`), it sends an event-channel
  notification to dom0. `qubes-guid` then wakes up, reads and unmasks the event channel, finds
  nothing to do, and goes back to sleep.

Every dom0→qube message (motion, keys, crossing, focus, configure, clipboard) therefore costs one
extra hypercall in the qube and one wasted dom0 wakeup.

**Evidence.** Source. Lab during 100 Hz motion: `qubes-guid` made 137 event-channel reads/s and had
235 wakeups/s for 100 X events/s.

**Fix** (`patches/qubes-gui-daemon-0001-txrx-vchan-request-read-notifications-only-when-ring-full.patch`).

- Return early when nothing is queued.
- Flush the double buffer with a non-blocking `libvchan_write()` (set blocking off around the write).
- libxenvchan then requests the read notification only when the queued data does not fit
  (`fast_get_buffer_space`, `io.c:175-188`, `275-280`), which is when it is actually needed.
- Compiled with `-Wall -Wextra -Werror` against the Fedora 44 and qubes-core-vchan-xen headers.
- **Not live-tested**: I did not build or run a custom dom0 daemon in the shared lab.

**Security.**

- No change to what dom0 reads, parses or validates (invariant 1). Only notification arming in
  dom0's own transport changes.
- A missed wakeup could only happen when dom0 has queued data and the ring is full. That is exactly
  when libxenvchan still arms the notification.
- The existing 1 s poll timeout also bounds any delay.

**Regression risk: low to medium** (vchan flow control).

- Test large clipboard pastes into a qube; that is why the double buffer exists.
- Test a paused or slow qube.
- `libvchan_set_blocking()` must exist in every libvchan variant the daemon is built against.

## 4. Damage forwarding: how it works, how much it costs, and whether merging rectangles is worth it

**Qube side.**

- One Damage object per top-level window with `XDamageReportRawRectangles` (`vmside.c:636-637`).
  It is never subtracted; subtract has no effect at the raw level (xserver `damageext.c:416`).
- The X server reports one event per rectangle of each request's damage region. miext/damage
  normally reports **one bounding box per request** (`damage.c:1941-1945`).
- The main loop (`vmside.c:3129-3176`):
  1. polls the vchan, X and driver file descriptors;
  2. handles one X event (`XPending`/`XNextEvent`);
  3. handles all pending vchan messages;
  4. repeats.
- Each DamageNotify (`:1860-1874`) goes to `process_xevent_damage` (`:383-408`):
  - O(n) linked-list lookup;
  - sends `MSG_WINDOW_DUMP` first if the window's pixmap changed;
  - writes one `MSG_SHMIMAGE` (12-byte header + 16-byte body) with **two** `libvchan_send` calls
    (`gui-agent/txrx-vchan.c:46-53`).
- There is no merging per window or per drain.
- There is no XSync/XFlush in this path. XSync is only used on window creation (`:639`), docking
  (`:1763`) and clipboard (`:2647`).

**dom0 side.**

- `qubes-guid` handles **one** vchan message per loop iteration (`xside.c:5397-5410`) and calls
  `XPending` between messages.
- `XPending` → `poll_for_event` → `require_socket` → `xcb_take_socket` flushes XCB's queue
  (libX11 `xcb_io.c:250-255`). So each message becomes one `ShmPutImage` request (`xside.h:313-341`,
  unchecked, no round trip) and **one `writev`** (lab: 101 writes/s at 95 msg/s). Updates are not
  held back: the lab pixel probe saw each single update appear without any later event.
- Validation per message is O(1) (`do_shm_update`, `xside.c:2558-2788`):
  - clamp to the window size;
  - keep the forced border free for override-redirect windows (up to 2 `XDrawRectangle` when an
    update touches the edge);
  - clamp to the image size.
- Window lookup is an O(n) linked list (`xside.c:4257`, `common/list.c:37-46`); irrelevant at
  realistic window counts.
- dom0 Xorg copies w×h×4 bytes from the grant-mapped memory (mapped read-only by shmoverride,
  `shmoverride.c:115-122`) into the redirected window pixmap; xfwm4 composites at its own frame rate.

**Measured message rates.**

- Real hardware, terminal with TUIs: 1–28 msg/s, 1.0–1.25 msg per agent wakeup, which is about one
  message per GTK3 frame.
- Lab, synthetic client (`evidence/gen.out`, `evidence/qs.out`): 1, 50 or 200 `XFillRectangle` per
  frame always gave **1 message per frame**. Xlib merges them into one PolyFillRectangle and damage
  reports its bounding box.
- Lab, xterm with `top` (refresh every 0.5 s): about 17 msg/s, i.e. about 8.5 messages per refresh
  (one per redrawn line).
- Lab dom0 cost at 95 small-rectangle msg/s (`evidence/ds.out`): `qubes-guid` 0.2 %, Xorg 0.4 %,
  xfwm4 0.2 % of a CPU, about 85 µs per message end to end in the nested lab (lab only).

**Estimate.**

- For one-present-per-frame toolkits (GTK3, Qt, Chromium), merging per drain could remove only the
  0–25 % of messages that share a wakeup: well below 0.1 % of a CPU at 30 fps.
- For core-X applications like xterm it would turn about 8 messages per refresh into 1–2. That is
  still only tens of messages per second.
- **Recommendation: do not prioritise.**

**Safe design if it is ever wanted (qube only).**

- Collect damage per window while draining the X queue.
- Merge into the bounding box only if that wastes less than about 25 % of the area; otherwise send
  the older rectangle first.
- Flush all pending damage **before writing any other message**. This keeps the ordering of
  `CONFIGURE`/`UNMAP`/`DESTROY`/`WINDOW_DUMP`. A `MSG_SHMIMAGE` after `MSG_DESTROY` would make
  `qubes-guid` exit (`xside.c:4267-4271`).
- Flush before `poll()`.

dom0 already validates every rectangle independently, so nothing changes there.

**Minor.** Sending header and body with one `libvchan_send` would avoid a second notification in the
rare case where dom0 wakes up between the two halves.

## 5. Tray-icon tinting (byte-identical improvement)

**What the code does.** In the default `TRAY_TINT` mode (`xside.c:4917`), each damage event of a
docked window goes through `tint_tray_and_update()` (`trayicon.c:232-280`):

1. `XCreatePixmap` of the **whole** icon;
2. `xcb_shm_put_image` of the **whole** icon (`:247-256`);
3. a synchronous `XGetImage` of the damaged rectangle (`:257`);
4. per pixel: `XGetPixel`, `rgb_to_hls` and `hls_to_rgb` in double precision (about 24 ns/pixel),
   then `XPutPixel` (`:260-275`);
5. `XPutImage` (`:276`) and free.

`fill_tray_bg_and_update()` (`:45-129`, `TRAY_BACKGROUND` mode) uses the same full-pixmap pattern.

**Fix** (`patches/qubes-gui-daemon-0002-trayicon-tint-only-updated-area-cache-tint.patch`):

- Put only the damaged w×h rectangle into a w×h pixmap and read it back at (0,0).
- Replace the per-pixel HLS round trip with a lookup table built on first use per `qubes-guid`
  process. It is indexed by (minimum channel, maximum channel), which is all `rgb_to_hls` uses for
  lightness, and built with the same functions.
- The table is reset in `init_tray_tint()`.

**Proof of identical output** (`evidence/tint_eq.c`, `evidence/tint-equivalence.txt`):

- Checked all 16,777,216 colours × 10 label colours × saturation reduction on/off × white hack
  on/off = 671,088,640 pixels: **0 mismatches**, with both `-O2` and `-O2 -march=x86-64-v3`.
- A smaller 511-entry table indexed by min+max is **not** identical (27.6 M mismatches), so the
  (min,max) key is required.
- Tint math drops from about 55 µs to 2.5 µs per 48×48 update. The table takes 0.2–0.6 ms to build
  and uses 256 KiB, only in `qubes-guid` processes that actually have tray icons.
- The daemon files compile with `-Wall -Wextra -Werror`. The X request change was not live-tested.

**Security.** Same validation (`do_shm_update` clamps are unchanged) and the same output pixels.
The one round trip per update stays: removing it would require the daemon to read the grant-mapped
pixels itself, which would be a new mapping into dom0 and is rejected under invariant 1.

**Impact.** Small; it matters only for animated tray icons, for example NetworkManager connecting
or download progress. Not measured live.

## 6. Minor

- The agent polls with a 1000 ms timeout (`gui-agent/txrx-vchan.c:85-88`) and `qubes-guid` uses
  `VCHAN_DEFAULT_POLL_DURATION` = 1000 ms (`xside.h:76`, `xside.c:5414`). Lab idle: exactly 1 wakeup/s
  each per running GUI qube, so 2/s per qube.
- Both timeouts could be infinite, because closing a vchan also signals the event channel. The
  timeouts are a cheap safety net, so I leave this optional.

## Checked, no problem found

- **icon-sender (qube).** Real hardware: 0.23 wakeups/s and 29 s of CPU in 8.3 days. It does wake on
  every PropertyNotify of every top-level window (`icon-sender:77-79`, `312-323`), re-sends icons
  even when unchanged, and packs pixels one by one in Python (`:273-275`). The observed rate makes
  this irrelevant.
- **icon-receiver (dom0) and qubesimgconverter.**
  - Tinting is vectorised integer numpy (`qubesimgconverter/__init__.py:96-158`); the domain list is
    refreshed once per connection.
  - While icons for not-yet-existing windows are cached (at most 5), every dom0 CreateNotify
    re-queries `_NET_CLIENT_LIST` (`icon-receiver:164-246`, `266-288`).
  - Lab: icon-receiver at 0.0 % CPU over 23 h.
- **xfwm4 Qubes patches.**
  - Decorations are cached per label colour in a hash table (`0001-Qubes-decoration.patch:1066-1083`).
  - Label and VM name are read when a window is managed.
  - Frames are redrawn only on state or title changes.
- **Cursor.** `MSG_CURSOR` is sent only when XFixes reports a cursor change; lookup is a bsearch over
  a sorted table (`vmside.c:3063-3066`).
- **Clipboard.** On demand only.
- **`MSG_WINDOW_DUMP` and grant mapping.**
  - One dump per new backing pixmap (map, resize). dom0 Xorg maps it through gntdev (shmoverride)
    with one `xcb_aux_sync` per dump (`xside.c:3999`).
  - Interactive resizing remaps the whole window on every step: inherent and short-lived.
  - Finding 1 does not change this path.
- **Fullscreen and video.** One full-frame copy per frame in dom0 Xorg, plus compositing. xfwm4
  unredirects fullscreen windows by default (`unredirect_overlays = true` in the lab dom0).
- **qube Xorg rendering.** Software rendering (fb/pixman) is inherent apart from finding 1.

## Evidence files (`aws:/srv/qubes-lab/runs/perf-broad-20261208/gui/`)

- `evidence/realhw-observations.txt`: lifetime numbers, cumulative gntalloc index, microbenchmark.
- `evidence/rt-samples.txt`, `evidence/rt-samples2.txt`: 74 live real-hardware samples.
- `evidence/ab-results.txt`: lab A/B runs A, B and C, with build sha256 sums.
- `evidence/tint-equivalence.txt`, `evidence/tint_eq.c`, `evidence/tint_eq2.c`: tint proof.
- Lab outputs: `evidence/gen.out`, `qs.out`, `ds.out`, `probe.out` (synthetic damage);
  `qsu.out`, `dsu.out`, `motion2.out` (motion).
- Scripts: samplers, the read-only vchan ring-counter reader (`gui-vchanrate.py`), A/B scripts.
- `patches/`: `qubes-gui-agent-linux-0001-*`, `qubes-gui-daemon-0001-*`, `qubes-gui-daemon-0002-*`
  (`git format-patch`, on `perf/gui-review-20261208`; not pushed, no PR or issue opened).

## Not verified / limitations

- Lab CPU percentages are inflated and the host was overloaded. The A/B comparisons are
  same-run relative numbers.
- Findings 3 and 5 are compile-tested only; finding 2's fix is not prototyped.
- I did not measure Qt, Firefox or Chromium behaviour under finding 1. I expect them not to be
  affected because they present without creating a pixmap per frame; this is unverified.
- Latency of single updates could not be measured accurately because of clock skew between the qube
  and dom0. Updates were not delayed until a later event.
