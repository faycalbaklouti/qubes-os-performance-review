# Bare-metal runs (2026-12-10 and 2026-12-11)

These results come from one rented server running Qubes OS R4.3.2 directly on the hardware: Xen on bare metal, no
nested virtualization. They are labelled **REAL HW (bare metal, rented server)**. Each directory holds one test, its
`RESULTS.md`, its scripts and its raw logs.

| Directory | What was tested |
|---|---|
| [`qmemman/`](qmemman/RESULTS.md) | QubesOS/qubes-core-admin#1006: qmemman rebalances surplus memory at most every 5 s. Stock -> PR -> stock twice, plus 8 of the 10 planned scenarios, one of them with memory made short, and a rerun of the raised-maximum case with the fix ([`qmemman/s3b-rerun/`](qmemman/s3b-rerun/RESULTS.md)). |
| [`gui/`](gui/RESULTS.md) | qubes-gui-agent-linux: the qube's X driver grant-shares only window backing pixmaps ("dummyqbs: grant-share only window backing pixmaps"). Three loads, 3 stock/patched pairs each, in the qube's real GUI session; a rerun of the GTK load with the dom0 screen on; a window check read back in dom0. |
| [`forkserver/`](forkserver/RESULTS.md) | qubes-gui-agent-linux: start the qrexec fork server before autostart. 10 stock/patched pairs each for a fresh AppVM, a preloaded disposable and a fresh disposable. The change was dropped: the first window did not appear sooner. |
| [`guid/`](guid/RESULTS.md) | qubes-gui-daemon: ask for vchan read events only on a full ring. dom0's qubes-guid with and without the change, 3 interleaved pairs per load, and 18 functional checks per build. |
| [`blkback/`](blkback/RESULTS.md) | Linux xen-blkback series (idle rings sleep; a halted ring stays freezable). dom0 as the disk backend, 80 rings from 17 qubes, stock and patched interleaved; functional tests and the halted-ring freezer case. The guest-side reproducer is not published. |

## The machine

- OVH dedicated server (RISE-1): Intel Xeon E-2386G, 6 cores (Xen runs with the Qubes default `smt=off`), 32 GiB
  DDR4 ECC, Samsung PM9A1 NVMe, Intel X550 network card, UEFI with VT-d and EPT.
- It is a server board: no GPU (dom0's X server draws on the management controller's VGA) and no S3 suspend.

## Software

- Qubes OS R4.3.2 installed from the ISO. dom0 was updated on 2026-12-10 to the current and security-testing
  repositories: Xen 4.19.6-7, dom0 kernel 6.18.64-1, qubes-core-dom0 4.3.53, qubes-gui-daemon 4.3.20.
- Template fedora-44-xfce, updated the same day (qubes-core-agent 4.3.48, qubes-gui-agent 4.3.21). Qubes run the
  dom0-provided kernel 6.18.64-1.

## Differences from a normal installation

- No disk encryption.
- No sys-net, sys-firewall or sys-usb: the network card stays in dom0, so the qubes have no network.
- NetworkManager and sshd run in dom0 with root login by key, a serial console is enabled, and lightdm logs the user
  in automatically.

## Notes on the files

- Addresses and names of the server, its management controller and the lab machines that drove the tests are
  replaced by placeholders such as `<server-net>`, `<bmc>`, `<aws-host>` and `<lab-run>`.
- Files over 128 KB are in each directory's `raw-large.tar.xz`, at the same paths; `LARGE-FILES.md` lists them.
