# Broad Qubes OS desktop performance review — shared brief for every reviewer

Goal (from the user): find real performance bottlenecks, wasted CPU (idle wakeups, polling,
busy loops, redundant work), wasted memory/disk I/O, and latency problems in ALL components of a
typical Qubes OS 4.3 desktop, and propose (and where feasible prototype) fixes that improve
performance WITHOUT changing any security guarantee or the Qubes security model. The user
explicitly called out "wasted CPU in NetVMs" (sys-net, sys-firewall, sys-whonix, VPN qubes) as an
example.

## Hard security invariants (a proposal that breaks any of these is rejected, say so explicitly)
1. dom0 and every dom0 daemon (GUI daemon, audio daemon, qrexec daemon, qubesd, qubesdb, etc.)
   must keep treating everything that comes from a qube as untrusted: no removed or weakened
   validation, no new parsing of qube data in dom0, no new shared-memory/grant mapping from a qube
   into dom0 beyond what exists today, no new privileges, no new cross-qube channel, no qrexec
   policy relaxation.
2. Do not propose disabling security features: smt=off, speculative-execution mitigations, IOMMU,
   stubdomains for HVM qubes, PCI isolation, firewall rules / fail-closed behaviour, page scrubbing
   (xen_scrub_pages, Xen scrubbing), disposable semantics, colored borders / window-title prefix /
   tray-icon tinting, clipboard and policy confirmations, update notifications, AppArmor/SELinux.
   No cross-qube page sharing (KSM/dedup), no shared caches across security domains, nothing that
   creates a new timing channel between qubes.
3. A change confined to the qube side (agent code) cannot weaken dom0 as long as dom0's handling is
   unchanged, because dom0 already has to handle arbitrary input from a compromised qube. Still
   state why the change keeps the qube's own isolation and behaviour.
4. Keep observable behaviour that users rely on (update checks still happen, memory balancing still
   works, firewall rules still apply immediately, logs still exist where they matter for security).

## Where things are
- Fresh shallow clones of the CURRENT upstream default branches (fetched 2026-12-08):
  `ssh aws` then `/srv/qubes-lab/runs/perf-broad-20261208/src/<repo>`;
  commit list: `/srv/qubes-lab/runs/perf-broad-20261208/notes/upstream-commits.txt`.
  Whonix/Kicksecure sources partly in `/srv/qubes-lab/repos/` (helper-scripts, privleap,
  onion-grater, anon-*), others can be shallow-cloned from github.com/Whonix or
  github.com/Kicksecure into `/srv/qubes-lab/runs/perf-broad-20261208/src/`.
- Live nested lab: Qubes OS 4.3.2, Xen 4.19.6 (credit2), dom0 kernel 6.18, qubes-core-dom0 4.3.53,
  gui-daemon 4.3.18, qrexec 4.3.15, desktop-linux-manager 4.3.26. Run dom0 commands with
  `ssh dom0 '<cmd>'` (from this machine; it proxies through `aws`). In dom0, `qvm-run -p --no-gui
  <vm> '<cmd>'` runs in a qube (`-u root` for root). A non-invasive /proc profiler is at
  dom0:`/tmp/vmprofile-perfbroad.py` (usage: `python3 /tmp/vmprofile-perfbroad.py SECONDS TOPN`;
  pipe it into a qube with `qvm-run -p --no-gui VM 'python3 - 30 25' < /tmp/vmprofile-perfbroad.py`).
- Baseline idle profile already taken (dom0 + sys-firewall, sys-net, sys-usb, sys-whonix):
  `aws:/srv/qubes-lab/runs/perf-broad-20261208/notes/lab-idle-baseline-20261208-0010.txt`.
- The machine you run on (`disp4869`) is itself a disposable qube on the user's REAL Qubes OS 4.3
  hardware (Fedora 44 template, qubes-core-agent 4.3.48, gui-agent 4.3.21, qubes-utils 4.3.19,
  qrexec 4.3.15). Read-only /proc observations of its own Qubes agents are real-hardware evidence.
  It has ~1.8 GiB free RAM and a 1 GiB /tmp: never build, clone or store large files locally.

## Lab caveats you MUST account for
- Nested virtualization (Xen inside KVM on AWS): timer interrupts, hypercalls and event channels cost
  much more than on hardware; absolute CPU % is inflated. Wakeup COUNTS and call COUNTS are still
  meaningful; CPU % is only an indication. Earlier work showed a nested-lab speedup that did NOT
  reproduce on real hardware (QubesOS/qubes-core-qrexec#258), so never claim a speedup from the lab
  alone — say "lab only".
- Lab deviations from defaults (do not attribute their effects to Qubes): Xen cmdline has
  `spec-ctrl=no`; qube kernelopts contain `systemd.journald.forward_to_console=1
  systemd.journald.max_level_console=debug sysctl.vm.mem_profiling=1` (so the xenconsoled log
  volume in dom0 is a lab artifact). CORRECTION (01:45): `xen_scrub_pages=0 swiotlb=2048` ARE Qubes
  defaults (qubes-linux-utils grub/grub.qubes-kernel-vm-support), and the Qubes initramfs re-enables
  scrubbing at runtime (qubes-linux-utils dracut/simple/init.sh writes 1 to .../scrub_pages); the
  user's real qube shows scrub_pages=1. Check other settings before attributing behaviour to defaults.
- The lab is SHARED with other sessions. Do NOT touch, restart, reconfigure or shut down existing
  qubes (sys-*, udp703-*, qrx-*, qdb-test, qperf-*, personal, work, ...). Do not restart dom0
  services, do not change dom0 config persistently, do not install packages in dom0 or templates.
  If you need a qube to measure, create a throwaway one named `pb-<area>-<n>` (at most 2 at a time,
  memory 400 MB, maxmem 1500 MB), and `qvm-remove -f` it when done. Never panic or overload dom0.
- DISK NOTICE (01:20): the AWS host disk is at 97% and the lab qcow2 (virtual 120 GiB, 72 GiB used, never
  shrinks) grows with every new block a qube writes. No dnf/apt installs in throwaway qubes unless essential,
  at most ONE throwaway qube at a time (two only for a pair measurement), remove it right after, test data
  <= 256 MiB and deleted right after.
- AWS host disk is 96% full: keep everything you write under
  `/srv/qubes-lab/runs/perf-broad-20261208/` and small (no builds larger than ~200 MB).
- Never print or copy secrets (`/home/user/aws`, `/home/user/ghub`, SSH private keys).

## Evidence discipline
For every finding give: component + exact file:line at the upstream commit above; what the code does
today; WHY it wastes CPU/memory/IO/latency; the evidence tier you actually have (source reading only /
live lab observation / real-hardware observation / microbenchmark), with numbers; estimated impact on a
typical desktop (e.g. "10 wakeups/s per running qube"); the proposed minimal fix; an explicit
security argument (which invariants it touches and why it is still safe); risk of regressions; and
whether upstream already has an issue/PR (search github.com/QubesOS/qubes-issues if useful, with
`gh` not required — plain `curl` on api.github.com works, unauthenticated is fine for a few
queries). Do NOT invent findings; "no problem found" for a subsystem is a valid result. Rank findings
by real-world impact. Mark anything you could not verify as unverified.

## Output
Write your report as Markdown to
`aws:/srv/qubes-lab/runs/perf-broad-20261208/notes/<AREA>.md` (AREA given in your task), and return a
concise summary (top findings with file:line, evidence tier, impact estimate, fix, security argument)
in your final message. Keep tool outputs small (use head/grep/sed -n), the local machine is low on RAM.
