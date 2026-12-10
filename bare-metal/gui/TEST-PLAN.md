# Test plan: bare-metal before/after of "dummyqbs: grant-share only window backing pixmaps"

This test answers two questions on a real Qubes OS R4.3.2 machine:

1. Does every kind of qube window still display correctly in dom0 with the patched qube X driver?
2. Does the patched driver use less qube Xorg CPU for the same work, because it stops allocating grant
   pages for temporary pixmaps?

It compares two drivers built from the same qubes-gui-agent source with the same compiler: the stock
source, and the stock source plus the patch. Only one throwaway qube runs them. Nothing on disk changes.

## What is compared

| Item | Value |
|---|---|
| Patch | `patch/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch` (release4.3 variant; the main variant has the same diff) |
| Source | qubes-gui-agent 4.3.21-1.fc44 SRPM (tag v4.3.21, commit a7528d1); newest in fc44 `current` and `current-testing`; `security-testing` has no fc44 gui-agent |
| Stock driver | `kit/drivers/4.3.21-1.fc44/dummyqbs_drv.stock.so`, sha256 `960ee301...ebba` |
| Patched driver | `kit/drivers/4.3.21-1.fc44/dummyqbs_drv.patched.so`, sha256 `ad6637bd...0e72` |
| Shipped driver | sha256 `ef2ccd62...ac9f`; the stock rebuild has the same instructions (see `build/out/.../compare.txt`) |
| Host | Qubes OS R4.3.2 on bare metal; dom0 updated to current + security-testing; dom0 X on the BMC VGA, lightdm autologin of `user` |
| Template | fedora-44-xfce, updated to current + current-testing + security-testing |

If the qube has another qubes-gui-agent version, `bm-gui.sh push` stops. Rebuild the drivers with one
command: `build/build.sh VERSION-RELEASE`.

## How the drivers are swapped

- The chosen driver file is bind-mounted over `/usr/lib64/xorg/modules/drivers/dummyqbs_drv.so` inside
  the throwaway qube. The template is not touched. A qube restart also removes the mount.
- `qubes-gui-agent` is restarted, which starts a new Xorg with the mounted file.
- Every window records the sha256 of the file the running Xorg has really mapped
  (`/proc/PID/map_files`). A window whose hash is not the intended driver is excluded.
- `restore` removes the mount, restarts the agent, and checks that the loaded driver equals the digest in
  the RPM database.

## Two measurement modes

| Mode | What runs | Why |
|---|---|---|
| `private` | A second Xorg `:1` inside the qube, built from its `xorg-qubes.conf` without input devices, the lab's `redirect.py` keeping windows composite-redirected, then the workload | The nested-lab method, so the numbers can be set side by side with the lab's. One change: the config keeps `Load "glamoregl"` (see below) |
| `e2e` | The qube's real GUI session (`:0`), shown in dom0 through `qubes-guid` | The real path, required before the change leaves draft; also measures dom0's Xorg and the qube's `qubes-guid` |

Why `glamoregl` stays loaded: the shipped driver and both kit drivers are linked with `-z now`, so every
symbol must resolve when Xorg loads the driver, including glamor's. Without `Load "glamoregl"` Xorg
stops with "undefined symbol: glamor_egl_create_textured_pixmap_from_gbm_bo". The lab removed that
line and used drivers built without `-z now`. glamor is still not started in the qube, because it has no
`/dev/dri/renderD128`.

## Workloads

| Name | What it does | Equal-work check |
|---|---|---|
| `idle` | No client; noise floor | none |
| `term` | The lab load, unchanged: `xfce4-terminal` 120x40 running `clear; ls -l /usr/bin \| head -38; sleep 0.25` (full redraw 4 times per second) | terminal CPU |
| `gtkimg` | GTK3 window 960x600 repainted completely with image content at 30 frames/s | frames per second |
| `browser` | Firefox (kiosk, local page, no network) animating an image-filled 960x600 canvas at 30 frames/s | frames per second, read from the window title |

GTK3 paints each frame into a new pixmap, so `term` and `gtkimg` exercise the patched code path.
Firefox is expected not to, so `browser` checks the claim that such programs are unaffected.
`gtkimg` and the tray icon need Python GTK3 in the template (`python3-gobject`, `python3-cairo`,
`gobject-introspection`); `push` checks it. If Firefox cannot hold 30 frames/s, both arms are compared
at the rate they reach.

## Schedule

For each workload: 3 pairs in ABAB order (stock, patched, stock, patched, ...). Each window restarts the
GUI agent (e2e) or the private Xorg, starts the workload, waits 30 s, and measures 40 s. These are the
lab's timings. Expect about 1.5 hours for both modes and the window check.

## What is measured in each window

| Metric | Source |
|---|---|
| Xorg user and kernel CPU | clock ticks of the qube's Xorg from `/proc/PID/stat`, read just before and after the lab's `abmeas.py` (it rounds to 0.1 %) |
| Lab metrics | the unchanged `abmeas.py` line: CPU, context switches ("wakeups/s"), minor faults, workload CPU, grant churn, live grant mappings |
| Grant churn | the gntalloc driver gives every allocation a file offset from a counter that only grows; `abmeas.py` polls Xorg's `/proc/PID/maps` every 10 ms and reports the offset advance between the first and last new mapping per second (MB/s), and how many new mappings it saw |
| Frame rate | `gtkimg` frame counter file; Firefox window title |
| dom0 cost (e2e) | CPU of dom0's Xorg and of the qube's `qubes-guid` over the same 40 s |
| Displayed in dom0 (e2e) | distinct colours in dom0's copy of the workload window |

## Functional check of window kinds (real session, both drivers)

The lab's `wins.py` and `tray.py` create the window kinds the design notes list. dom0 then reads the
pixels it displays (the lab's `d0check.py`) and saves PNG screenshots.

| Window | Pass when (patched driver) |
|---|---|
| Normal window: resized, unmapped and mapped again, a client pixmap copied in | dom0 shows `11aa33`, and `3355ff` at (110,110); same samples as stock |
| ARGB depth-32 window, resized | `2266cc`; same as stock |
| Override-redirect window (menu-like), resized | `cc8800`; same as stock |
| Shaped window | `9933cc` inside the shape; same samples as stock, also outside the shape |
| Tray icon (GTK status icon with a two-colour image) | docked, at least two colours, same colours as stock |
| Terminal resized from dom0 (`xdotool`) | shows content (8 or more colours) |
| Qube state | no "can't dump window without grant table allocation" or "Failed to get window dump" lines; agent alive |

The raw XEMBED icon of `wins.py` showed black in dom0 even with the stock driver in the lab. It is
listed but not judged.

## Pass and fail rules (applied by `kit/analyze.py`)

| Check | Pass | Otherwise |
|---|---|---|
| Driver identity | loaded sha256 is the intended driver | window excluded |
| Same Xorg | the measured Xorg is the one whose driver was checked | window excluded |
| Visible (e2e) | 8 or more colours in dom0's copy | window excluded |
| Runs | at least 3 valid windows per driver | INSUFFICIENT |
| Same work | `term`: terminal CPU within 15 % (or 0.2 points); `gtkimg`, `browser`: frame rate within 5 % | NOT SAME WORK; a lower patched frame rate is flagged as a possible regression |
| Mechanism (`term`, `gtkimg`) | stock shows new grant mappings in every window, patched in none | FAIL if patched shows any |
| Xorg CPU, Xorg kernel time | every patched window below every stock window, and the mean at least 10 % lower: LOWER | "no clear difference"; HIGHER (the mirror rule) is a regression |
| dom0 cost (e2e) | not HIGHER by the same rule | HIGHER is a regression |
| Window kinds | every row passes | any failure blocks the change |
| Restore | `RESTORED` line | qube left modified |

**Claim rule.** "Speed-up shown on real hardware" needs all of these for e2e `term`: enough runs, same
work, mechanism, Xorg CPU LOWER, and a passing window check. If only the mechanism passes, the result is
"grant churn removed, no measurable speed-up for this load".

## What the result can claim

- On this one machine, with the versions `preflight` records: whether the patched driver stops the
  transient grant allocations, and how qube Xorg CPU changes, for these four loads.
- Whether the listed window kinds look the same in dom0 with both drivers, with screenshots.
- Whether dom0's Xorg and the qube's `qubes-guid` cost more with the patched driver.

## What it cannot claim

- **Typical desktops.** The loads are synthetic. Numbers apply to these loads only.
- **Other display hardware.** dom0 draws on a server BMC VGA without 3D acceleration. dom0 compositing
  costs differ on laptops and desktop GPUs. The qube side renders in software on any machine.
- **openQA.** The openQA GUI tests are not part of this run.
- **Latency, responsiveness, power.** Not measured.
- **Other setups.** Debian or Whonix templates, Qt programs, GPU passthrough (glamor), sys-gui,
  multiple monitors and HiDPI are not covered.
- **Long-term stability.** The run lasts about 1.5 hours.
- **Statistics.** 3 pairs per load on one machine; min-max ranges, no significance test.
- **Security.** Only that fewer pages are granted to the GUI domain, counted from Xorg's mappings.
- **The nested lab.** Absolute numbers are not comparable with the lab's; only directions are.

## Keeping the noise down

- Run no other user qubes during the test. `preflight` records `xl list`.
- Do not move the mouse over the test windows. Pointer motion wakes the qube's agent and Xorg.
- Optional: keep the CPU at a fixed speed with `xenpm set-scaling-governor performance` and restore
  the recorded governor afterwards. `preflight` records the governor either way.
- Optional: stop screen blanking in dom0 (`xset s off -dpms` in the desktop session) so dom0
  compositing does not stop halfway.
