# Bare-metal result: "dummyqbs: grant-share only window backing pixmaps"

On a bare-metal Qubes OS R4.3.2 server, the patched qube X driver cut the qube's Xorg CPU time for the two loads that create temporary pixmaps, and no temporary grant mapping was seen with it. In the qube's real GUI session the terminal load used 34 % less qube Xorg CPU (2.39 % -> 1.57 % of one core) and the GTK image load 45 % less (9.16 % -> 5.06 %). Xorg's kernel time fell by about 95 % (0.69 % -> 0.03 % and 3.35 % -> 0.22 %). The GTK load drew the same number of frames with both drivers; for the terminal, equal work is only checked coarsely (see "How it was run"). In the main run the dom0 screen saver covered the screen, so its dom0 numbers leave out the cost of drawing the frames on the screen. A rerun with the screen on and the patched driver first in each pair measured that cost for the GTK load: dom0's Xorg used 23.63 % of one core with stock and 23.86 % with the patched driver (+1 %, higher in all three pairs), and qubes-guid 0.46 % with both. The qube's Xorg showed a similar reduction there (9.89 % -> 5.75 %, -42 %). Firefox showed no difference above 1-2 clock ticks. Every window kind looked identical in dom0 with both drivers, including the override-redirect window (menus, tooltips), which a rerun with the dom0 screen saver off could read (16:38-16:40 UTC).

The nested-lab result holds up on real hardware. With the lab's own method (a private Xorg in the qube) the terminal load gives qube Xorg CPU 2.80 % -> 1.61 % of one core (-42 %), Xorg kernel time 0.92 % -> 0.02 % (-97 %) and grant churn 32.5 MB/s -> none seen. The nested lab measured 2.45 % -> 1.45 % (-41 %), 0.85 % -> 0.1 % (-88 %) and 31 MB/s -> 0.

Tier: REAL HW (bare metal, rented server), 2026-12-10. All 48 A/B windows were valid and no regression was flagged. The test plan's "speed-up shown" claim needs five things for the real-session terminal load. Four are met: enough runs, same work (by the coarse terminal check), grant churn removed, and qube Xorg CPU LOWER. The fifth, a passing window check, is not met by the main run: its check is FAIL because dom0 could not read back override-redirect windows under the screen saver, with either driver. So by the plan's own rule the main run alone does not meet the claim, and `kit/analyze.py` says "SPEED-UP NOT CLAIMED" for it. The rerun's window check (same host and versions, screen saver off) is PASS, so together the five gates are met. The plan calls that "speed-up shown"; here it means lower qube Xorg CPU for the same work, since no speed or latency was measured. `analyze.py` reads one results directory at a time, so its output for the main run still says "SPEED-UP NOT CLAIMED".

That the patched driver makes no temporary grants at all rests on its code and its unit test, not on this run alone. The patch adds one check to `qubes_create_pixmap()`: a pixmap whose usage hint is not `CREATE_PIXMAP_USAGE_BACKING_PIXMAP` gets ordinary memory from `fbCreatePixmap()`. The patch's unit test creates client pixmaps, bitmaps, scratch pixmaps, glyph pictures and shared pixmaps and expects no grant pages for them, and expects grant pages for window backing pixmaps (24-bit and ARGB). It fails 15 checks on stock 4.3.21 and passes all on the patched source (`build/out/4.3.21-1.fc44/unit-test-demoted-*.log`, built with gcc 16's one pre-existing warning kept as a warning). On the host, a 10 ms poll of the qube Xorg's mappings saw no new grant mapping in any patched window, and every patched window with a client ended with exactly one live mapping, the client's own window (idle windows had none).

## Headline numbers

The qube's real GUI session, with its windows mapped in dom0 and painted by qubes-guid (e2e). During this main run the dom0 screen showed the screen saver (confirmed by the rerun's state record, see "How it was run"). Each load ran 3 stock/patched pairs with 40 s windows, stock first in every pair. Values are mean [min-max] of the 3 windows per driver, CPU in % of one CPU.

| Load | Qube Xorg CPU, stock -> patched | Xorg kernel time, stock -> patched | Grant allocations with stock (patched: none seen) | Same work, stock / patched | dom0 Xorg CPU, stock / patched | qubes-guid CPU, stock / patched |
|---|---|---|---|---|---|---|
| term | 2.39 [2.37-2.40] -> 1.57 [1.55-1.57] (-34 %) | 0.69 [0.67-0.70] -> 0.03 [0.02-0.05] (-95 %) | 20.6 [20.5-20.6] MB/s; 59 [53-64] new mappings seen | terminal CPU 0.7 [0.7-0.7] / 0.7 [0.7-0.8] | 0.54 [0.54-0.54] / 0.55 [0.52-0.57] | 0.08 [0.07-0.09] / 0.09 [0.07-0.10] |
| gtkimg | 9.16 [9.04-9.27] -> 5.06 [5.02-5.12] (-45 %) | 3.35 [3.22-3.42] -> 0.22 [0.20-0.22] (-94 %) | 77.4 [77.4-77.5] MB/s; 263 [260-269] seen | 30.1 [30.1-30.1] / 30.1 [30.1-30.2] frames/s | 2.24 [2.22-2.25] / 2.30 [2.29-2.32] | 0.38 [0.34-0.42] / 0.44 [0.40-0.47] |
| browser | 2.47 [2.45-2.50] -> 2.46 [2.45-2.50] (0 %) | 0.17 [0.17-0.17] -> 0.14 [0.12-0.15] (7 vs 5-6 clock ticks, not counted as a change) | none seen | 21.4 [21.4-21.5] / 21.5 [21.5-21.5] frames/s | 2.35 [2.32-2.37] / 2.37 [2.35-2.40] | 0.38 [0.37-0.40] / 0.38 [0.37-0.39] |
| idle | 0.00 [0.00-0.00] -> 0.00 [0.00-0.00] | 0.00 [0.00-0.00] -> 0.00 [0.00-0.00] | none seen | - | 0.01 [0.00-0.02] / 0.00 [0.00-0.00] | 0.01 [0.00-0.02] / 0.01 [0.00-0.04] |

The grant figure that measures volume is the MB/s rate. The counts of new mappings are only sightings: a 10 ms poll misses temporary pixmaps that are allocated and freed between two polls (see "How grant allocations were measured"). For GTK, 77.4 MB/s at 30.1 frames/s is about 2.6 MB of grants per frame, a little more than one 960x600 frame (2.3 MB).

Three numbers were slightly higher with the patched driver in the main run, all below the plan's 10 % threshold and within 1-4 clock ticks per 40 s. For gtkimg, dom0's Xorg was higher in all three pairs (about 89, 90 and 90 clock ticks against 93, 92 and 92; 2.24 % -> 2.30 % of one core, +3 %). qubes-guid read 0.38 % against 0.44 % of one core (+15 %), but pair by pair it went down once and up twice (about 17/16, 16/19 and 14/18 ticks). In private mode the qube Xorg used 42, 42 and 41 ticks with stock against 43, 43 and 43 for Firefox (1.04 % -> 1.07 %, +3 %); the e2e Firefox windows don't show it. In the main run stock always ran first in each pair. The rerun reversed the order for GTK, with the screen on: dom0's Xorg was again higher with the patched driver in all three pairs (23.60, 23.62 and 23.67 % against 23.84, 23.87 and 23.87 % of one core, +1 %, about 10 clock ticks per 40 s), so that difference is not an order effect, though it stays far below the plan's threshold and its cause wasn't looked for. qubes-guid used 0.46 % with both drivers there. The private Firefox difference was not rerun. Window preparation took the same time with both drivers. Each e2e measurement began about 74.5 s after the previous one for the terminal and 75.5 s for GTK, whichever driver came next: for the terminal 74.48, 74.62 and 74.49 s into a patched window and 74.49 and 74.47 s into a stock one (`t0` in `ab-e2e.log`).

The window check passed for every window kind with both drivers: normal (resized, remapped, with a client pixmap), ARGB, shaped, the tray icon, a terminal resized from dom0, and the override-redirect window. In the main run the override-redirect window read black with both drivers, because the dom0 screen saver covered the screen. The rerun with the screen saver off read it as `cc8800` with both drivers, and the kit's window-check verdict for the rerun is PASS (details below).

## What was compared

The change is "dummyqbs: grant-share only window backing pixmaps" for the qube-side X driver in qubes-gui-agent-linux. Stock 4.3.21 allocates Xen grant pages for every pixmap the qube's X server creates. The patched driver allocates them only for window backing pixmaps, the only pixmaps dom0 ever maps. Temporary pixmaps (GTK frames, glyph caches, icons) become ordinary memory.

Two drivers were built from the same qubes-gui-agent 4.3.21-1.fc44 source with the same compiler. Only the patch differs.

| Driver | sha256 |
|---|---|
| shipped in qubes-gui-agent-4.3.21-1.fc44 (the qube's own) | `ef2ccd62...ac9f` |
| stock rebuild (same instructions as shipped) | `960ee301...ebba` |
| patched rebuild | `ad6637bd...0e72` |

## Machine and versions

REAL HW (bare metal, rented server). Xen runs directly on the hardware, with no nested virtualization.

| Item | Value |
|---|---|
| Server | OVH RISE-1, GIGABYTE MX33-BS1, Intel Xeon E-2386G (6 cores, Xen `smt=off`), 32 GiB ECC, NVMe |
| dom0 display | ASPEED AST2500 BMC VGA, Xorg modesetting driver, 1024x768, glamor off ("Refusing to try glamor on llvmpipe"), xfwm4 4.18 compositing on, `unredirect_overlays` on |
| Qubes | R4.3.2, dom0 updated 2026-12-10 to current + security-testing (`check-upgrade` found nothing newer at 13:31 UTC at the end of the previous test on this host, and again at 15:02 UTC after this one) |
| Xen / dom0 kernel | xen 4.19.6-7.fc41, kernel 6.18.64-1.qubes.fc41 |
| dom0 GUI | qubes-gui-daemon 4.3.20-1, qubes-gui-dom0 4.3.20-1, xorg-x11-server-Xorg 21.1.23-3.fc41 |
| CPU frequency | hwp driver, turbo on, left at the host's defaults |
| Template | fedora-44-xfce, updated 2026-12-10 (current + security-testing) |
| Test qube | throwaway AppVM `perf2bm-gui-1` from fedora-44-xfce, 4000 MB fixed memory (no balancing), 2 vCPUs, no network, PVH, kernel 6.18.64-1.qubes.fc41 |
| Lab deviations from a stock install (see the bare-metal README) | no disk encryption; generic initramfs; serial console; the NIC, NetworkManager and sshd (root key login) stay in dom0, with no sys-net, sys-firewall or sys-usb, so qubes have no network; lightdm autologin of `user`; dom0 draws on the BMC VGA |
| Qube packages | qubes-gui-agent 4.3.21-1.fc44, xorg-x11-server-Xorg 21.1.26-1.fc44, xen-libs 4.21.2-6.fc44, gtk3 3.24.52-3, python3-gobject 3.56.3-1, firefox 162.0-1 |

No package was installed anywhere for this test. Python GTK3 already worked in fedora-44-xfce, and python3-xlib and xdotool were already in dom0. Nothing else ran: `qvm-ls --running` showed only dom0 before the test qube was created. default-dvm stayed halted; it carries an empty `preload-dispvm` feature left by the previous test.

## How it was run

The kit in `kit/` ran from the AWS lab host against dom0 over SSH (`bm-run/kit.sh` is `kit/bm-gui.sh` with the host's SSH key). The steps were those of the kit's `all` (preflight, create, push, wincheck, ab-private, ab-e2e, restore, collect, analyze), run one at a time, then destroy. Two additions: a `restore` before private mode, and two reruns of the window check after kit fixes (see "Kit changes made during the run").

The drivers are swapped only inside the throwaway qube: the chosen file is bind-mounted over the qube's `dummyqbs_drv.so` and qubes-gui-agent is restarted, which starts a new Xorg. Every measurement window hashes the driver file that the measured Xorg really has mapped (`/proc/PID/map_files`, `via=map_files` on this host). A window whose hash is not the intended driver is dropped.

| Mode | What runs |
|---|---|
| e2e | The qube's real GUI session. qubes-guid maps its windows in dom0 and paints them; during the main run the dom0 screen showed the screen saver (see the screen saver paragraph below). Also measures dom0's Xorg and the qube's qubes-guid process over the same 40 s. |
| private | The nested lab's method: a second Xorg `:1` inside the qube with the chosen driver, windows kept composite-redirected, nothing shown in dom0. |

Each load ran 3 pairs per mode in a fixed order: stock first and patched second in every pair, with no BA pairs to balance order effects. Each window restarts the GUI agent (e2e) or the private Xorg, starts the load, waits 30 s and measures 40 s. These are the nested lab's timings.

| Load | What it does | Same-work check |
|---|---|---|
| idle | no client | none |
| term | xfce4-terminal 120x40 running a loop of `clear`, a full `ls -l` and `sleep 0.25`, a little under 4 redraws per second, not counted (the lab's load) | the terminal process's CPU, coarse (see below) |
| gtkimg | GTK3 window 960x600 repainted with image content at 30 frames/s | frames per second |
| browser | Firefox kiosk animating an image-filled 960x600 canvas at 30 frames/s | frames per second |

Qube Xorg CPU comes from clock ticks in `/proc/PID/stat` read around the lab's `abmeas.py` (100 Hz, so 0.025 % steps over 40 s). The pass rules are in `TEST-PLAN.md`: "LOWER" needs every patched window below every stock window and a mean change of at least 10 %.

The dom0 screen saver was active for the whole main run. Before the rerun, at 16:35 UTC, `xfce4-screensaver-command --query` said it was active and `--time` said it had been active for 17,955 s, that is since 11:36:44 UTC, 5 minutes after the autologin. Its full-screen override-redirect windows were on top (pid 2222) and the root grab was one colour. logind reported `LockedHint=no`, and `--deactivate` brought the desktop back without a password, so it blanked the screen but had not locked it (`bm-run/raw/*-40-ss-state-before.txt`). The main run could not see this: its `pgrep` could not match the process names, which Linux cuts to 15 characters, and `xset s off -dpms` at 13:44 does not deactivate xfce4-screensaver. The qube-side numbers don't depend on this. The main run's dom0 Xorg and qubes-guid numbers were taken with the screen covered, so the cost of putting the frames on the screen is not in them.

The rerun ran at 16:35-16:48 UTC. After the state record above, it switched off the X screen saver timer and DPMS, ran `xfce4-screensaver-command --deactivate`, and kept the screen saver inactive with `xfce4-screensaver-command --poke` every 30 s from a loop in the user session. An `org.freedesktop.ScreenSaver` inhibit was tried first, but that name isn't on the session bus here. The poke loop also ran during the rerun's measurement windows: one short command every 30 s in dom0, the same for both drivers. Two gates had to pass before any measurement: the root grab showed 27 colours, and a dom0-only override-redirect window read `cc8800`. Then `kit.sh -o results/rerun-ss-off create push wincheck restore collect analyze`, three e2e gtkimg pairs with `--order BA`, `restore collect analyze` and `destroy` ran on a fresh throwaway qube. Afterwards the poke loop was stopped, the X settings put back, and `--activate` returned the screen saver to its found state (`bm-run/raw/*-46-ss-restore.txt`, `*-40-ss-state-after.txt`).

Before private mode, the kit's `restore` put the qube's own session back on the packaged driver, so only the private Xorg ran a test driver. Private mode ran 13:56:55-14:27:27 UTC and e2e mode 14:27:35-14:57:16 UTC, with no other qube running and no extra dom0 logins during the 40 s measurements (progress was read from the AWS-side log).

Two effects of this machine apply to both drivers equally. The dom0 screen is 1024x768, so the 120x40 e2e terminal didn't fit and xfwm4 maximized it to 1024x713; the private Xorg kept the full window (about 1222x945). That is why the e2e terminal's stock churn is lower than the private one's (20.6 against 32.5 MB/s): the two windows differ in area by the same factor, 1.58. Firefox drew exactly 859 frames in each of its 12 windows (about 21.5 frames/s), with both drivers and in both modes, so the browser load is compared at that rate, as the plan allows.

### How grant allocations were measured

`abmeas.py` reads the qube Xorg's `/proc/PID/maps` every 10 ms and counts each new `/dev/xen/gntalloc` mapping it sees. A temporary pixmap that is allocated and freed between two polls is never seen, so these counts (59 per window for the e2e terminal, 263 for GTK) are sightings and a lower bound, not totals. The rate is the better measure. gntalloc gives every allocation a file offset from a counter that only grows, so the offset advance between the first and last sighting, divided by the time between them, is the allocation volume in MB/s (decimal), including the allocations that were never seen. With the patched driver no new mapping was seen in any window, so there is no rate to compute there. That fits the code path described above, but on its own it can't exclude a mapping shorter than 10 ms. The polling itself doesn't cause the CPU difference: before each e2e measurement started, with no polling running, the qube Xorg had already used 80, 80 and 77 clock ticks with stock against 55, 55 and 55 with the patched driver for the terminal, and 304, 302 and 301 against 168, 170 and 171 for GTK (start-up plus the 30 s warm-up).

### How weak the terminal's equal-work check is

The terminal load has no frame counter. Equal work is judged only from the terminal process's CPU as `abmeas.py` prints it, rounded to 0.1 % of a CPU. That is 4 clock ticks in 40 s, against about 28 ticks of terminal CPU. Stock read 0.7, 0.7 and 0.7 %, patched 0.7, 0.8 and 0.7 % (private mode: 0.7, 0.6 and 0.7 % with both drivers). This rules out a large change in the terminal's work, but not one below about 15 %. Indirect support: in all six e2e terminal windows qubes-guid made 7 context switches per second and dom0's Xorg 37 or 38, so dom0 got the same stream of updates with both drivers. The GTK and Firefox loads count frames exactly: 1206-1207 and 859 frames per 40 s window with both drivers.

## A/B results

Mean [min-max] over the valid windows of each driver. CPU is % of one CPU, from the qube Xorg's clock ticks (100 Hz over 40 s, so 0.025 % steps). The "change" rows compare the patched mean with the stock mean; they stay empty where both means are below 0.05 % of a CPU (2 clock ticks in 40 s). "New grant mappings seen" are sightings from the 10 ms poll, not totals. The MB/s column is the allocation volume and says "none seen" where no new mapping was seen, so no rate exists (see "How grant allocations were measured"). The verdict lines use the kit's rules from `TEST-PLAN.md`.

### Real GUI session, windows mapped in dom0 (e2e)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure | dom0 Xorg CPU % | qubes-guid CPU % |
|---|---|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 1 [1-1] | - | 0.01 [0.00-0.02] | 0.01 [0.00-0.02] |
| idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 0 [0-0] | - | 0.00 [0.00-0.00] | 0.01 [0.00-0.04] |
| idle | change |  | - | - |  |  |  |  | - | - |
| term | stock | 3 | 2.39 [2.37-2.40] | 0.69 [0.67-0.70] | 59 [53-64] | 20.6 [20.5-20.6] | 69 [64-71] | terminal CPU 0.7 [0.7-0.7] | 0.54 [0.54-0.54] | 0.08 [0.07-0.09] |
| term | patched | 3 | 1.57 [1.55-1.57] | 0.03 [0.02-0.05] | 0 [0-0] | none seen | 1 [1-1] | terminal CPU 0.7 [0.7-0.8] | 0.55 [0.52-0.57] | 0.09 [0.07-0.10] |
| term | change |  | -34 % | -95 % |  |  |  |  | +1 % | +4 % |
| gtkimg | stock | 3 | 9.16 [9.04-9.27] | 3.35 [3.22-3.42] | 263 [260-269] | 77.4 [77.4-77.5] | 24 [24-24] | 30.1 [30.1-30.1] frames/s | 2.24 [2.22-2.25] | 0.38 [0.34-0.42] |
| gtkimg | patched | 3 | 5.06 [5.02-5.12] | 0.22 [0.20-0.22] | 0 [0-0] | none seen | 1 [1-1] | 30.1 [30.1-30.2] frames/s | 2.30 [2.29-2.32] | 0.44 [0.40-0.47] |
| gtkimg | change |  | -45 % | -94 % |  |  |  |  | +3 % | +15 % |
| browser | stock | 3 | 2.47 [2.45-2.50] | 0.17 [0.17-0.17] | 0 [0-0] | none seen | 9 [9-9] | 21.4 [21.4-21.5] frames/s | 2.35 [2.32-2.37] | 0.38 [0.37-0.40] |
| browser | patched | 3 | 2.46 [2.45-2.50] | 0.14 [0.12-0.15] | 0 [0-0] | none seen | 1 [1-1] | 21.5 [21.5-21.5] frames/s | 2.37 [2.35-2.40] | 0.38 [0.37-0.39] |
| browser | change |  | -0 % | -19 % |  |  |  |  | +1 % | -1 % |

Verdicts (kit rules, TEST-PLAN.md):

- idle: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a; dom0 Xorg no clear difference (-100%, ranges overlap or change < 10%); qubes-guid no clear difference (+100%, ranges overlap or change < 10%).
- term: runs ok (3+3 valid windows); same work ok (terminal CPU 0.70% vs 0.73%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -34%); Xorg kernel time LOWER (ranges do not overlap, -95%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (+4%, ranges overlap or change < 10%).
- gtkimg: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, +0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -45%); Xorg kernel time LOWER (ranges do not overlap, -94%); dom0 Xorg no clear difference (+3%, ranges overlap or change < 10%); qubes-guid no clear difference (+15%, ranges overlap or change < 10%).
- browser: runs ok (3+3 valid windows); same work ok (fps 21.4 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (-0%, ranges overlap or change < 10%); Xorg kernel time LOWER (ranges do not overlap, -19%); dom0 Xorg no clear difference (+1%, ranges overlap or change < 10%); qubes-guid no clear difference (-1%, ranges overlap or change < 10%).

The kit's rule calls the e2e browser kernel time LOWER, but that is 7, 7 and 7 clock ticks with stock against 5, 6 and 6 with the patched driver in 40 s (0.025 % steps). This report doesn't count a 1-2 tick difference as a change. The "-100%" and "+100%" in the kit's idle verdict line come from single clock ticks and mean nothing: dom0's Xorg used 1 tick in one stock window and none with the patched driver, and qubes-guid used 1 tick in one stock window and 2 in one patched window. The terminal-CPU figures in the verdict lines (0.70 % vs 0.73 %) are means of values rounded to 0.1 %.

### Lab method, private Xorg :1 in the qube (private)

| Load | Driver | Valid windows | Qube Xorg CPU % | Xorg kernel % | New grant mappings seen (10 ms poll) | Grant churn MB/s | Live grant mappings | Same-work measure |
|---|---|---|---|---|---|---|---|---|
| idle | stock | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 1 [1-1] | - |
| idle | patched | 3 | 0.00 [0.00-0.00] | 0.00 [0.00-0.00] | 0 [0-0] | none seen | 0 [0-0] | - |
| idle | change |  | - | - |  |  |  |  |
| term | stock | 3 | 2.80 [2.80-2.80] | 0.92 [0.87-0.97] | 75 [73-76] | 32.5 [32.4-32.6] | 71 [71-71] | terminal CPU 0.7 [0.6-0.7] |
| term | patched | 3 | 1.61 [1.60-1.65] | 0.02 [0.02-0.02] | 0 [0-0] | none seen | 1 [1-1] | terminal CPU 0.7 [0.6-0.7] |
| term | change |  | -42 % | -97 % |  |  |  |  |
| gtkimg | stock | 3 | 7.19 [7.14-7.22] | 2.98 [2.92-3.07] | 231 [227-237] | 77.4 [77.4-77.5] | 24 [24-24] | 30.1 [30.1-30.1] frames/s |
| gtkimg | patched | 3 | 3.56 [3.55-3.57] | 0.14 [0.12-0.15] | 0 [0-0] | none seen | 1 [1-1] | 30.1 [30.1-30.1] frames/s |
| gtkimg | change |  | -51 % | -95 % |  |  |  |  |
| browser | stock | 3 | 1.04 [1.02-1.05] | 0.11 [0.10-0.12] | 0 [0-0] | none seen | 9 [9-9] | 21.5 [21.4-21.5] frames/s |
| browser | patched | 3 | 1.07 [1.07-1.07] | 0.10 [0.10-0.10] | 0 [0-0] | none seen | 1 [1-1] | 21.5 [21.4-21.5] frames/s |
| browser | change |  | +3 % | -8 % |  |  |  |  |

Verdicts (kit rules, TEST-PLAN.md):

- idle: runs ok (3+3 valid windows); same work n/a (no client); grant churn report only; Xorg CPU n/a; Xorg kernel time n/a.
- term: runs ok (3+3 valid windows); same work ok (terminal CPU 0.67% vs 0.67%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -42%); Xorg kernel time LOWER (ranges do not overlap, -97%).
- gtkimg: runs ok (3+3 valid windows); same work ok (fps 30.1 vs 30.1, -0.0%); grant churn ok: stock allocates transient grants in every window, patched in none; Xorg CPU LOWER (ranges do not overlap, -51%); Xorg kernel time LOWER (ranges do not overlap, -95%).
- browser: runs ok (3+3 valid windows); same work ok (fps 21.5 vs 21.5, +0.0%); grant churn report only; Xorg CPU no clear difference (+3%, ranges overlap or change < 10%); Xorg kernel time no clear difference (-8%, ranges overlap or change < 10%).

<details><summary>Every measurement window (in run order)</summary>

| Window | Valid | Loaded driver | Xorg CPU % | kernel % | maps seen | churn MB/s | live maps | workload CPU % | frames/s | dom0 Xorg % | guid % | visible colours |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| private-idle-1-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-1-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-idle-2-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-2-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-idle-3-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | - | - | - |
| private-idle-3-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | - | - | - |
| private-term-1-stock | yes | 960ee301 | 2.80 | 0.87 | 73 | 32.6 | 71 | 0.7 | - | - | - | - |
| private-term-1-patched | yes | ad6637bd | 1.60 | 0.02 | 0 | none seen | 1 | 0.7 | - | - | - | - |
| private-term-2-stock | yes | 960ee301 | 2.80 | 0.90 | 75 | 32.4 | 71 | 0.6 | - | - | - | - |
| private-term-2-patched | yes | ad6637bd | 1.60 | 0.02 | 0 | none seen | 1 | 0.6 | - | - | - | - |
| private-term-3-stock | yes | 960ee301 | 2.80 | 0.97 | 76 | 32.5 | 71 | 0.7 | - | - | - | - |
| private-term-3-patched | yes | ad6637bd | 1.65 | 0.02 | 0 | none seen | 1 | 0.7 | - | - | - | - |
| private-gtkimg-1-stock | yes | 960ee301 | 7.19 | 2.92 | 230 | 77.4 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-1-patched | yes | ad6637bd | 3.55 | 0.15 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-2-stock | yes | 960ee301 | 7.22 | 3.07 | 237 | 77.4 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-2-patched | yes | ad6637bd | 3.55 | 0.12 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-3-stock | yes | 960ee301 | 7.14 | 2.95 | 227 | 77.5 | 24 | 1.3 | 30.1 | - | - | - |
| private-gtkimg-3-patched | yes | ad6637bd | 3.57 | 0.15 | 0 | none seen | 1 | 1.3 | 30.1 | - | - | - |
| private-browser-1-stock | yes | 960ee301 | 1.05 | 0.10 | 0 | none seen | 9 | 36.8 | 21.5 | - | - | - |
| private-browser-1-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.5 | - | - | - |
| private-browser-2-stock | yes | 960ee301 | 1.05 | 0.12 | 0 | none seen | 9 | 36.2 | 21.4 | - | - | - |
| private-browser-2-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.4 | - | - | - |
| private-browser-3-stock | yes | 960ee301 | 1.02 | 0.10 | 0 | none seen | 9 | 36.1 | 21.5 | - | - | - |
| private-browser-3-patched | yes | ad6637bd | 1.07 | 0.10 | 0 | none seen | 1 | 36.4 | 21.5 | - | - | - |
| e2e-idle-1-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.00 | 0.02 | - |
| e2e-idle-1-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-2-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-2-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.00 | - |
| e2e-idle-3-stock | yes | 960ee301 | 0.00 | 0.00 | 0 | none seen | 1 | 0.0 | - | 0.02 | 0.00 | - |
| e2e-idle-3-patched | yes | ad6637bd | 0.00 | 0.00 | 0 | none seen | 0 | 0.0 | - | 0.00 | 0.04 | - |
| e2e-term-1-stock | yes | 960ee301 | 2.37 | 0.70 | 60 | 20.5 | 71 | 0.7 | - | 0.54 | 0.07 | 415 |
| e2e-term-1-patched | yes | ad6637bd | 1.57 | 0.05 | 0 | none seen | 1 | 0.7 | - | 0.52 | 0.10 | 181 |
| e2e-term-2-stock | yes | 960ee301 | 2.40 | 0.70 | 53 | 20.6 | 64 | 0.7 | - | 0.54 | 0.09 | 181 |
| e2e-term-2-patched | yes | ad6637bd | 1.57 | 0.02 | 0 | none seen | 1 | 0.8 | - | 0.57 | 0.09 | 415 |
| e2e-term-3-stock | yes | 960ee301 | 2.40 | 0.67 | 64 | 20.6 | 71 | 0.7 | - | 0.54 | 0.09 | 415 |
| e2e-term-3-patched | yes | ad6637bd | 1.55 | 0.02 | 0 | none seen | 1 | 0.7 | - | 0.55 | 0.07 | 415 |
| e2e-gtkimg-1-stock | yes | 960ee301 | 9.16 | 3.42 | 261 | 77.4 | 24 | 1.5 | 30.1 | 2.22 | 0.42 | 67004 |
| e2e-gtkimg-1-patched | yes | ad6637bd | 5.02 | 0.20 | 0 | none seen | 1 | 1.5 | 30.1 | 2.32 | 0.40 | 67004 |
| e2e-gtkimg-2-stock | yes | 960ee301 | 9.04 | 3.22 | 269 | 77.4 | 24 | 1.5 | 30.1 | 2.25 | 0.39 | 66954 |
| e2e-gtkimg-2-patched | yes | ad6637bd | 5.12 | 0.22 | 0 | none seen | 1 | 1.5 | 30.2 | 2.29 | 0.47 | 67004 |
| e2e-gtkimg-3-stock | yes | 960ee301 | 9.27 | 3.42 | 260 | 77.5 | 24 | 1.5 | 30.1 | 2.24 | 0.34 | 66939 |
| e2e-gtkimg-3-patched | yes | ad6637bd | 5.05 | 0.22 | 0 | none seen | 1 | 1.5 | 30.1 | 2.30 | 0.45 | 67004 |
| e2e-browser-1-stock | yes | 960ee301 | 2.47 | 0.17 | 0 | none seen | 9 | 37.6 | 21.5 | 2.37 | 0.37 | 17079 |
| e2e-browser-1-patched | yes | ad6637bd | 2.50 | 0.12 | 0 | none seen | 1 | 37.9 | 21.5 | 2.37 | 0.37 | 17079 |
| e2e-browser-2-stock | yes | 960ee301 | 2.45 | 0.17 | 0 | none seen | 9 | 37.4 | 21.5 | 2.32 | 0.40 | 17079 |
| e2e-browser-2-patched | yes | ad6637bd | 2.45 | 0.15 | 0 | none seen | 1 | 37.1 | 21.5 | 2.35 | 0.37 | 17090 |
| e2e-browser-3-stock | yes | 960ee301 | 2.50 | 0.17 | 0 | none seen | 9 | 37.9 | 21.4 | 2.37 | 0.37 | 17079 |
| e2e-browser-3-patched | yes | ad6637bd | 2.45 | 0.15 | 0 | none seen | 1 | 37.3 | 21.5 | 2.40 | 0.39 | 17079 |

</details>

## Rerun: GTK with the dom0 screen on, patched first

Three e2e gtkimg pairs ran at 16:40-16:48 UTC with the dom0 screen saver off and the patched driver first in every pair (`--order BA`), on the same host with the same versions and kit (`results/rerun-ss-off/`). All 6 windows were valid: each hashed the intended driver through `map_files`, drew 1206 or 1207 frames, and showed 66,939 colours in dom0's copy.

| Driver | Qube Xorg CPU % | Xorg kernel % | Grant churn MB/s (new mappings seen) | Live grant mappings | Frames/s | dom0 Xorg CPU % | qubes-guid CPU % |
|---|---|---|---|---|---|---|---|
| stock (second) | 9.89 [9.84-9.91] | 3.42 [3.35-3.47] | 77.4 [77.4-77.4] (262 [255-266] seen) | 24 [24-25] | 30.1 [30.1-30.1] | 23.63 [23.60-23.67] | 0.46 [0.42-0.50] |
| patched (first) | 5.75 [5.72-5.77] | 0.18 [0.17-0.20] | none seen (0 seen) | 1 [1-1] | 30.1 [30.1-30.1] | 23.86 [23.84-23.87] | 0.46 [0.45-0.47] |
| change | -42 % | -95 % | | | | +1 % | +1 % |

In clock ticks per 40 s window, the qube's Xorg used 394, 397 and 397 with stock against 229, 231 and 231 with the patched driver. With the frames really drawn on the screen, dom0's Xorg used about 24 % of one core for this load, about ten times the main run's 2.2-2.3 % under the screen saver; qubes-guid stayed at about 0.4-0.5 %. The patched driver changed neither by more than 1 %. Both drivers used about 0.7 points more qube Xorg CPU than in the main run (9.16 % and 5.06 % there); the cause wasn't looked for, and the CPU frequency was not recorded.

## Window kinds in dom0

The lab's `wins.py` and `tray.py`, a redrawing terminal and glxgears ran in the qube's real session with each driver. dom0 then read back the pixels it holds for every window of the qube (the lab's `d0check.py`) and saved PNG screenshots of each window. The qube reported its grant mappings and any window-dump errors.

Final run of the check (run 3, 14:59-15:01 UTC, after the kit changes listed below):

| Window kind | dom0 pixels, stock | dom0 pixels, patched | Result |
|---|---|---|---|
| Normal window, resized, unmapped and mapped again, client pixmap copied in | `11aa33`, and `3355ff` at (110,110) | identical | PASS |
| ARGB depth-32 window, resized | `2266cc` | identical | PASS |
| Shaped window | `9933cc` inside the shape | identical, also outside the shape | PASS |
| Tray icon (GTK status icon of `tray.py`) | docked, 22x22, two colours `ff0000` and `ffc1c1` (the qube's red label tint) | identical | PASS |
| Terminal resized from dom0 to 800x500 | 797x489; 415 colours in the top-left 600x400 crop | 797x489; same 415 colours and same crop checksum (`720d5ed0`); full 797x489 PNG byte-identical | PASS |
| Qube state | no window-dump errors in Xorg or the agent, agent alive | same | PASS |
| Override-redirect window, resized | `000000` (screen saver on) | `000000` (screen saver on) | black in the main run; PASS in the rerun (`cc8800` with both), see below |
| Raw XEMBED icon of `wins.py` (listed, not judged, as in the lab) | black | black | - |
| glxgears (listed) | gear colour `c11800` | identical | - |

The qube's grant mappings during the same check show the mechanism directly:

| | Stock | Patched |
|---|---|---|
| Grant mappings in the qube's Xorg | 78 | 8 |
| Granted pages | 818 | 732 |
| By size (pages x count) | 1 x70, 2 x1, 16 x1, 33, 38, 40, 65, 173, 381 | 1 x2, 33, 38, 40, 65, 173, 381 |

With the patched driver, exactly the 8 visible windows stay granted. By size they are the two tray icons (1 page each), override-redirect 240x140 (33), shaped 240x160 (38), glxgears 200x200 (40), ARGB 300x220 (65), normal 520x340 (173) and the resized terminal 797x489 (381). Stock grants 70 more pixmaps on top. The override-redirect window's backing pixmap is granted with both drivers.

Screenshots of every window are in `results/root_perf2bm-dom0/dom0/wincheck/shots-stock/` and `shots-patched/`. In run 3 every window's PNG is byte-identical between the two drivers (normal, ARGB, shaped, tray icon, terminal, and the black override-redirect and raw XEMBED windows), except glxgears, which animates. The terminal's colour count and checksum cover only the top-left 600x400 crop that `d0visible.py` reads; the full-size comparison is the PNG. Both 797x489 terminal PNGs (sha256 `364f8bf27f02...` each) caught the frame right after the load's `clear`, so they show the menu bar and an empty black terminal. Run 2's 1024x713 terminal PNGs show the full text and are byte-identical too (sha256 `f1d743dab14b...` each; `dom0/wincheck-run2/shots-stock/window-0x3e001a6.png` and `shots-patched/window-0x3e001a9.png`).

### Rerun with the dom0 screen saver off (16:38-16:40 UTC)

The same check ran again with the screen saver deactivated (procedure in "How it was run"). Every row passed with both drivers, and the kit's verdict is PASS (`results/rerun-ss-off/RESULTS.md`). The override-redirect window read `cc8800` at all four sample points with stock and with the patched driver, and its PNGs are byte-identical between the drivers. All other rows read the same values as in the main run (normal `11aa33` with `3355ff`, ARGB `2266cc`, shaped `9933cc`, tray icon `ff0000`/`ffc1c1`, terminal 797x489 with 415 colours and checksum `720d5ed0`). The qube's grants were again 78 mappings (818 pages) with stock and 8 (732 pages) with the patched driver, the override-redirect window's 33 pages included. The full-screen grabs now show the qube's windows on the dom0 desktop, with the override-redirect window drawn above the terminal (`results/rerun-ss-off/dom0/wincheck/shots-stock/screen.png` and `shots-patched/screen.png`).

### Why dom0 read black in the main run

In the main run, dom0's pixel read-back (X `GetImage`) returned black for any override-redirect window, whoever created it. A dom0-only test program made its own override-redirect window filled with `cc8800` and read back `000000`. Its normal window in the same run read back the right colour (`bm-run/raw/*-05-probe-dom0-or.txt`). Inside the qube, the override-redirect window of `wins.py` held `cc8800` with the stock driver, and forcing a repaint did not change what dom0 read (`bm-run/raw/*-04-probe-or.txt`). So the main run could not judge the override-redirect row by dom0 pixels, with either driver.

The same read-back returned one solid colour for the whole root window, so the kit's full-screen `screen.png` files are black; all five from 13:44 to 15:01 are the same image. The per-window screenshots are real. The rerun showed the cause is the screen saver, not the display hardware. With it deactivated, the root grab showed 27 colours on the 32 px grid (the desktop, `results/rerun-ss-off/dom0/gates/screen.png`), a dom0-only override-redirect window read `cc8800`, and the qube's override-redirect window read `cc8800` with both drivers. This fits the xfwm4 4.18 code path: with `unredirect_overlays` on, as it is here, xfwm4 stops redirecting a full-screen override-redirect window such as the screen saver's, and then also unredirects every new opaque, unshaped override-redirect window (`map_win()` in its `compositor.c`, upstream copy in `bm-run/xfwm4-src/`). xfwm4's internal state was not traced on the host. None of this depends on the qube or its driver.

## What this shows and what it does not

It shows what happens on one bare-metal Qubes R4.3.2 machine with the versions above. The patched driver lowers qube Xorg CPU for the loads that use temporary pixmaps, and no temporary grant mapping was seen with it. With the frames on the screen (rerun, GTK), dom0's Xorg used 1 % more with the patched driver (23.86 % against 23.63 % of one core) and qubes-guid the same; the main run's dom0 numbers were taken under the screen saver and leave out that cost. The listed window kinds look the same in dom0 with both drivers, the override-redirect window included (rerun with the screen saver off).

It does not show the following.

- Typical desktops or laptops. This is a server board: dom0 draws on a BMC VGA (ASPEED AST2500) at 1024x768 with software rendering and no GPU. dom0's compositing cost on a laptop or desktop GPU differs. The qube side renders in software on any machine, so the qube Xorg numbers should carry over best, but no other machine was measured.
- openQA. The openQA GUI tests were not run.
- That the patched driver never makes a temporary grant. A 10 ms poll can miss very short mappings; that part rests on the driver code and its unit test.
- Real workloads, latency, responsiveness or power. The loads are synthetic and only CPU time, grant mappings and frame rates were measured.
- Other setups: Debian or Whonix templates, Qt programs, GPU passthrough (glamor), sys-gui, several monitors, HiDPI.
- Long-term stability. The whole run took about 80 minutes.
- Statistics beyond 3 pairs per load on one machine. The tables give mean and min-max, with no significance test, and in the main run stock always ran first in each pair (the GTK rerun reversed it).
- Security. The only security-relevant fact measured is that fewer pages are granted to dom0, counted from the qube Xorg's mappings.
- The nested lab's absolute numbers. Only directions are comparable.
- A fixed CPU frequency. Xen used the `hwp` driver with turbo on, and nothing recorded the frequency during the windows. A busier Xorg can run at a different frequency than a quieter one, so the percentages hold for this setting.
- Whole-qube CPU. Only the qube's Xorg and the client process were measured, not the GUI agent (`qubes-gui`) or the domain's total CPU time.
- Qubes 4.4 or `main`. The run used qubes-gui-agent 4.3.21 on R4.3.2. The X driver sources (`xf86-video-dummy/src`, `xf86-qubes-common`, `xf86-input-mfndev`) are the same on `main` (4.4.2, commit `2ff799a`), but `gui-agent/vmside.c` differs there, and no 4.4 system was run.
- What was on the dom0 screen during the main run: the screen saver. Only the rerun's screen grabs show the qube's windows.
- The terminal and Firefox loads with the dom0 screen on. Only GTK was rerun. There both drivers used about 0.7 points more qube Xorg CPU than under the screen saver, so the terminal's -34 % may be a little different with the screen on.

## Kit changes made during the run

Four steps failed or measured the wrong thing on the real host in ways the container dry runs could not show. Each was fixed with the smallest change and the step ran again. Two more changes after the run came from review: `analyze.py` applies the whole claim rule, and `preflight.sh` records the dom0 screen saver's state. The originals are in `bm-run/kit-orig/`, the full diff is `bm-run/KIT-CHANGES.diff`, and `kit/KIT-HISTORY.md` lists the changes in order.

| File | Change | Why |
|---|---|---|
| `kit/qube/swap-driver.sh`, `kit/qube/restore.sh` | `umount` -> `umount -l` before the agent restart | Once a driver is bind-mounted, the running Xorg keeps the file busy. The first window check stopped at the second swap with "umount: ... target is busy", and restore would have failed the same way. The restart that follows replaces that Xorg, and the `map_files` hash still proves which file the new Xorg loaded. |
| `kit/dom0/wincheck.sh` | also writes `d0visible.py`'s line for the dom0-resized terminal | `analyze.py` judges that row from a `VISIBLE` line that wincheck never wrote, so the row was silently skipped. |
| `kit/qube/clients.sh` | window-check terminal 80x24 instead of 100x30 | On the 1024x768 screen xfwm4 maximized the 100x30 terminal (`_NET_WM_STATE_MAXIMIZED_HORZ/VERT`, 1024x713), and dom0's resize to 800x500 changed nothing (`bm-run/raw/*-08-probe-term.txt`). At 80x24 the resize happens (797x489). |
| `kit/analyze.py` | `colours:(\S+)` -> `colours:(.+)` | `d0check.py` writes the colour list with spaces (`ff0000 x242,ffc1c1 x242`). The old pattern kept only the first colour, so the two-colour tray icon read as one colour and the tray row came out INCONCLUSIVE. The changed `analyze.py` still passes the kit's synthetic test (`bm-run/synthetic-recheck`, "synthetic check: PASS"). |
| `kit/analyze.py` (after the run) | "SPEED-UP SHOWN" now also needs a passing window check; when only that gate fails it prints "SPEED-UP NOT CLAIMED" with the reason | `TEST-PLAN.md`'s claim rule has five gates and the code checked four, so it printed "SPEED-UP SHOWN" for this run although the window check is FAIL. The kit's own `results/root_perf2bm-dom0/RESULTS.md` was regenerated with it and now says "SPEED-UP NOT CLAIMED"; the synthetic test still passes. |
| `kit/dom0/preflight.sh` (after the run) | also reports the dom0 screen saver (its processes matched with `pgrep -f`, `xfce4-screensaver-command --query` and xfconf through the session bus, logind `LockedHint`, `xset q`) and xfwm4's `unredirect_overlays` | This run's own check used `pgrep` without `-f`, which can't match process names cut to 15 characters, so it missed the active screen saver. Checked with `bash -n` and shellcheck; its first run on the host (16:35 UTC) found the active screen saver. |

The A/B run used the kit with the first two changes, and only the first is on its code path (the e2e driver swap). The third and fourth touch only the window check and its analysis, which ran again afterwards. The fifth changes only how the headline verdict is printed, and the sixth only adds read-only checks to preflight. None of the nested lab's scripts changed (`abmeas.py`, `redirect.py`, `wins.py`, `tray.py`, `qstate.sh`, `d0check.py`).

The window check therefore has three runs. Attempt 1 (13:44) stopped at the busy unmount after the stock half. Run 2 (13:54) passed with both drivers, but its terminal was still maximized. Run 3 (15:00) is the one reported above. Runs 1 and 2 are kept in `dom0/wincheck-attempt1/` and `dom0/wincheck-run2/`, and the console logs in `wincheck-attempt1.txt` and `wincheck-run2.txt`.

## Host restored to stock

The throwaway qube was removed with the kit's `destroy` at 15:02 UTC. The receipt at 15:02:48 UTC (`bm-run/raw/*-10-restore-proof.txt`) shows the following.

- `qvm-ls` lists default-dvm, dom0 and fedora-44-xfce again, only dom0 runs, and `xl list` shows only Domain-0.
- `perf2bm-gui-1`, its LVs, the dom0 scratch directory `/tmp/perf2bm-d0` and the temporary scripts in `/root` are gone.
- Nothing was installed or swapped in dom0 or the template. The bind mounts lived only inside the removed qube. `rpm -V` of qubes-gui-daemon, qubes-gui-dom0, xorg-x11-server-Xorg, xfwm4, python3-xlib and xdotool lists only `/usr/bin/X`, which points to Qubes' `X-wrapper-qubes`. That link was set at 11:15 UTC during the host's dom0 update, before this test began (`bm-run/raw/*-14-usr-bin-x.txt`).
- The template was not started during the test: no qubesd journal line names it after 13:40, and its logs were last written at 11:35.
- dom0 has no features, and default-dvm's features are unchanged, including the known empty `preload-dispvm` left by an earlier test on this host.
- The stock services run, and the dom0 X session is the same one as before the test (Xorg pid 1973, xfce4-session pid 2040).
- The X screen saver timer and DPMS settings are back to the recorded values (timeout 600, cycle 300, DPMS enabled, 600/0/900). The test didn't touch the xfce4-screensaver daemon, so its state is as the test found it.
- `dnf5 check-upgrade` with current + security-testing found nothing newer for dom0 at 15:02 UTC. The template's qubes-gui-agent 4.3.21-1.fc44 is the newest in the R4.3 fc44 current and current-testing repositories, and security-testing has none (`results/root_perf2bm-dom0/preflight.txt`).

The removed qube's dom0 logs (guid, qrexec, qubesdb, console, libxl) stay in `/var/log` as usual and were copied to `results/root_perf2bm-dom0/dom0-logs/`.

After the rerun, the receipt at 16:48:15 UTC (`bm-run/raw/*-47-restore-proof-rerun.txt`) shows the same stock state. Only dom0 runs; the second throwaway qube, its volumes, `/tmp/perf2bm-d0` and the screen-saver scratch directory are gone, and no poke loop is left. `rpm -V` lists only `/usr/bin/X`, the template wasn't started, and `check-upgrade` found nothing newer. The screen saver is as found: the same three processes (pids 2214, 2222 and 2232 under xfce4-session 2040, never restarted), active, `LockedHint=no`, X timeout 600 s and DPMS 600/0/900 with the monitor off, and its full-screen window on top again. Only its active-time counter restarted (5 s at 16:48:12 against 17,955 s at 16:35).

## Files

All paths are under this directory.

| Path | What it is |
|---|---|
| `RESULTS.md` | this file |
| `kit/KIT-HISTORY.md` | every change to the kit after it was built, with the reason |
| `results/rerun-ss-off/` | the rerun with the screen saver off: preflight, window check, BA gtkimg pairs, screenshots, restore and destroy |
| `bm-run/xfwm4-src/compositor.c` | upstream xfwm4 4.18.0 source behind the unredirect explanation |
| `KIT-HANDOFF.md`, `TEST-PLAN.md` | the kit's notes and test plan from before the run |
| `results/root_perf2bm-dom0/RESULTS.md`, `results.json` | the kit's own generated table and verdicts, and every number |
| `results/root_perf2bm-dom0/ab-private.log`, `ab-e2e.log` | raw A/B logs from dom0 (`*.follow.log` are the live copies) |
| `results/root_perf2bm-dom0/dom0/wincheck/` | final window check: `d0check-*.txt`, `qstate-*.txt`, `shots-stock/`, `shots-patched/` |
| `results/root_perf2bm-dom0/dom0/probe-or/` | the override-redirect and screen read-back probes |
| `results/root_perf2bm-dom0/qube/` | qube-side logs: private Xorg logs, workload logs, window-check client logs |
| `results/root_perf2bm-dom0/preflight.txt`, `preflight-qube.txt`, `create.txt`, `restore*.txt`, `destroy.txt` | versions, qube setup, the three restore proofs, removal |
| `bm-run/` | how the kit was driven: `kit.sh`, `ab-run.sh`, `bin/`, `ssh_config`, `mktables.py`, `KIT-CHANGES.diff`, `kit-orig/` |
| `bm-run/raw/` | every dom0 script this test ran, with its output, plus the AWS-side step logs |

