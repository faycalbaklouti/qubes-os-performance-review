# INCIDENT: the shared Qubes lab VM was killed by the AWS host OOM killer (2026-12-08 05:15:06 UTC)

Written by the `gui` verifier (verify-gui-fable) at 05:18 UTC. Facts only; I did not restart anything.

## What happened
- 05:13:37 UTC: a `python3 -m pytest -p no:cacheprovider -q --tb=no -rf qubes/tests/qmemman.py` run started on the AWS
  host with cwd `/dev/shm/fable-r3/mut` (parent `timeout 300 ...`, grandparent `bash -s`; a mutation-test loop of
  another session, not part of the gui work). Its memory grew by roughly 10 GB per minute.
- 05:15:06 UTC: host global OOM. The kernel killed the largest process, which was the Qubes lab QEMU
  (`/srv/qubes-lab/vm/qubes.pid` = 1502412, 24 GB RSS). The pytest had 15 GB at that moment.
  `dmesg`: `Out of memory: Killed process 1502412 (qemu-system-x86) total-vm:30767928kB, anon-rss:25211040kB`.
- 05:17:24 UTC: second global OOM; the kernel killed that pytest (pid 195086) at 41 GB RSS.
- 05:17:54 UTC: the same loop started the next pytest (pid 198088); it was at 3.2 GB after 18 s and growing the same
  way. I did NOT kill or stop it (it is not my process). Whoever owns `/dev/shm/fable-r3` should stop that loop or
  run it under `systemd-run --user -p MemoryMax=4G` / `ulimit -v`.
- The host has 61 GiB RAM (`free -g`), not 128 GiB. Three lab VMs (24 + 10 + 8 GB) leave about 17 GB of headroom.

## State now
- The Qubes OS 4.3.2 lab VM is DOWN (QEMU process gone; `ssh dom0` fails with
  `socat ... dom0-ssh.sock: Connection refused`). It was a hard kill: dom0 had no chance to shut down cleanly, so the
  qcow2 / LVM thin pool should be checked on the next boot. Last serial-log line is 05:13:07.9 UTC.
- The other two QEMU labs (`virtgpu-xenlab` pid 1150793, `virtgpu-attachlab` pid 1580665) were still running at 05:18.
- I did not restart the lab (standing rule: preserve the VM, record the blockage, do not reset it to obtain a result).

## Left behind in the lab image because of the kill (please clean up after the lab is booted again)
- Throwaway qube `pb-verify-gui-1` (AppVM, fedora-44-xfce, 400/1500 MB, no netvm) still exists:
  `qvm-remove -f pb-verify-gui-1`. Everything I put inside it was in its `/tmp` (tmpfs) and a bind mount; nothing
  persistent was changed in it or in the template.
- dom0 `/tmp/pbv-gui-fable/` was on tmpfs and is gone with the VM.

## Effect on results
- Any live-lab measurement that was running at 05:13-05:15 UTC is invalid or incomplete.
- gui finding 1: my own live re-check with the patched driver was cut off before it produced any output
  (only the stock-driver control runs completed). See `verify-gui-fable.md`.

## Update 05:22 UTC
- 05:21:29 UTC: third global OOM; the kernel killed the second runaway pytest (pid 198088) at 40.9 GB RSS, again
  about 3.5 minutes after it started. The loop under `/dev/shm/fable-r3/mut` may start further runs; each one drives
  the host into a global OOM. The two other QEMU labs were still alive at 05:21:40.

## Correction by the coordinator (05:35 UTC)
- The runaway mutation-test loop (cwd /dev/shm/fable-r3/mut, `pytest qubes/tests/qmemman.py` under `timeout 300`)
  belonged to THIS broad performance review: it was the qmemman round-3 adversarial verifier (Fable) started by the
  same coordinating session (session ses_dad0cd29fffeHWIgRCgNO9TLJL), not "another session". One of its mutants
  (removing the "try later" assignment in the deferred-balance timer) made the unit test allocate without bound
  (~10 GB/min); `timeout 300` did not bound memory. The verifier has finished; no fable-r3 process or
  /dev/shm/fable-r3 directory remains (checked 05:33 UTC); host memory is back to ~36 GiB free.
- Lesson applied: memory-unbounded test/mutation runs on the shared host must run under a memory cap
  (e.g. `systemd-run --user --scope -p MemoryMax=4G` or `prlimit --as`).
- The coordinator restarts the lab VM with the documented /srv/qubes-lab/scripts/boot-qubes-vm.sh (standing rule:
  keep the lab running). Throwaway qubes left behind by this review must be removed after boot (pb-verify-gui-1).

## Recovery status (coordinator, ~06:15 UTC)
- Lab VM rebooted 05:36 UTC with boot-qubes-vm.sh; dom0 reachable via hvc1 and dom0-ssh from ~05:27 dom0 time;
  qubesd and qubes-qmemman active; sys-net, sys-firewall, sys-usb, sys-whonix autostarted; vm-pool thin pool
  activated (23.4 % data, 21.1 % metadata) with no LVM/thin/ext4 errors in the boot journal.
- Leftover throwaway qube pb-verify-gui-1 removed (exact name).
- NOT restored: the dom0 graphical session. dom0 is at the LightDM greeter (no autologin configured), so the XFCE
  session with the qui-* widgets that was running before the crash is not logged in. Sessions that need a dom0 GUI
  session must log in again (not attempted by the coordinator).
- Side effect of the GUI implementer after the reboot: the shared template fedora-44-xfce was started by a
  qvm-run check at 06:04:52 UTC and cleanly shut down at 06:05:54 UTC (only the command "true" ran; boot logs may have been
  written to its root volume).
