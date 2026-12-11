#!/usr/bin/python3
"""perf2bm scenario 3b rerun (dom0), from the first run's act_s3b.py: the grower's maximum memory is raised while it
grows, by a dom0 write of its xenstore memory/hotplug-max (what main's qubesd writes on a live maxmem change; 4.3.53's
qmemman re-reads it at every balance). Per repeat:
  reset    wait until the grower's reported use is back down, then empty its swap (swapreset.sh in the guest), so that
           its reported use is memory in RAM and every repeat starts with the planned headroom;
  cap      write hotplug-max = CAP and wait until qmemman has set the grower's target at or below CAP and its memory
           followed (settled), then QUIET_S seconds, then (series 3 on) until its reported use is at most GATE_USED_KIB,
           the start-state gate's bound (after a repeat with swap-out the guest gives memory back over 30-50 s);
  start    start grow3gw.py in the grower (it waits on stdin; its ready line carries MemTotal, MemAvailable, SwapTotal
           and SwapFree) and wait GUEST_WAIT_S seconds; record the start state (reported use, used swap, MemAvailable,
           headroom below the old maximum) in a start_state mark;
  mode "start": write hotplug-max = RAISE, then send the start line at once;
  mode "short": send the start line first and write hotplug-max = RAISE once the grower has reported SHORT_MIB more
           used memory than CAP (the realistic variant);
  after the growth (3 GiB at 1 GiB/s, held 5 s), wait AFTER_S seconds (the scored window ends 10 s after it).
After the last repeat: reset, cap and settle, so the next run starts the same way.
Prints MARK lines in lib.sh's format; mono is time.monotonic(), the clock of journald -o short-monotonic and rec2.py.
Usage: act_s3br.py K MODE
"""
import re
import subprocess
import sys
import time

import xen.lowlevel.xc  # pylint: disable=import-error
import xen.lowlevel.xs  # pylint: disable=import-error

GROWER = "perf2bm-qm-g"
CAP = 1500 * 1024
RAISE = 8000 * 1024
SHORT_MIB = 100
USE_DOWN_KIB = 1200 * 1024
USE_DOWN_MAX_S = 60
QUIET_S = 0.5
GATE_USED_KIB = 840 * 1024
GATE_MAX_WAIT_S = 2
GUEST_WAIT_S = 0.2
AFTER_S = 0.3
SETTLE_MAX_S = 60
FIRST_SLEEP_S = 0.1
GUEST_CMD = ('python3 /home/user/perf2bm/grow3gw.py; echo "py_rc=$?"; '
             'dmesg | grep -ci "out of memory" | sed "s/^/dmesg_oom_lines=/"')
SWAPRESET_CMD = "bash /home/user/perf2bm/swapreset.sh"

xs = xen.lowlevel.xs.xs()
xc = xen.lowlevel.xc.xc()


def mark(name, t=None, extra=""):
    if t is None:
        t = time.monotonic()
    print("MARK %s mono=%.6f wall=%.6f %s" % (name, t, time.time(), extra), flush=True)


def key(d, k):
    return "/local/domain/%d/memory/%s" % (d, k)


def read_int(d, k):
    v = xs.read("", key(d, k))
    return int(v) if v is not None and v.isdigit() else None


def mem_kb(d):
    return next(x["mem_kb"] for x in xc.domain_getinfo() if x["domid"] == d)


def state(d):
    return "used_kib=%s target_kib=%s mem_kb=%d hotplug_max=%s" % (
        read_int(d, "meminfo"), read_int(d, "target"), mem_kb(d), read_int(d, "hotplug-max"))


def kv(text):
    return dict(re.findall(r"(\w+)=(\S+)", text))


def swap_reset(d, label):
    t0 = time.monotonic()
    used = read_int(d, "meminfo")
    while (used is None or used > USE_DOWN_KIB) and time.monotonic() - t0 < USE_DOWN_MAX_S:
        time.sleep(0.2)
        used = read_int(d, "meminfo")
    mark("use_down_%s" % label, extra="waited_s=%.1f used_kib=%s" % (time.monotonic() - t0, used))
    t1 = time.monotonic()
    r = subprocess.run(["timeout", "120", "qvm-run", "-p", "-u", "root", GROWER, SWAPRESET_CMD],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True)
    line = " ".join(r.stdout.split()) or "no_output=1"
    mark("swapreset_%s" % label, extra="%s qvm_run_rc=%d call_s=%.2f" % (line, r.returncode, time.monotonic() - t1))


def settle(d, i):
    t0 = time.monotonic()
    while True:
        tgt, cur = read_int(d, "target"), mem_kb(d)
        # mem_set() writes the target 16 MiB under the value it sets in Xen
        if tgt is not None and tgt + 16384 <= CAP and cur <= CAP + 2048:
            mark("settled_%s" % i, extra="waited_s=%.1f %s" % (time.monotonic() - t0, state(d)))
            return
        if time.monotonic() - t0 > SETTLE_MAX_S:
            mark("settle_timeout_%s" % i, extra=state(d))
            return
        time.sleep(0.1)


def wait_gate(d, i):
    t0 = time.monotonic()
    used = read_int(d, "meminfo")
    while (used is None or used > GATE_USED_KIB) and time.monotonic() - t0 < GATE_MAX_WAIT_S:
        time.sleep(0.5)
        used = read_int(d, "meminfo")
    mark("gate_wait_%d" % i, extra="waited_s=%.1f used_kib=%s" % (time.monotonic() - t0, used))


def repeat(i, d, mode):
    swap_reset(d, i)
    xs.write("", key(d, "hotplug-max"), str(CAP))
    mark("cap_%d" % i, extra="hotplug-max=%d" % CAP)
    settle(d, i)
    time.sleep(QUIET_S)
    wait_gate(d, i)
    p = subprocess.Popen(["timeout", "180", "qvm-run", "-p", "-u", "root", GROWER, GUEST_CMD],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    first = p.stdout.readline().strip()
    ready = kv(first) if first.startswith("ready") else {}
    mark("guest_ready_%d" % i, extra=" ".join("%s=%s" % x for x in ready.items()) if ready else "line=%s" % first.replace(" ", "_"))
    time.sleep(GUEST_WAIT_S)
    pre = state(d)
    mark("pre_%d" % i, extra=pre)
    used = kv(pre).get("used_kib", "None")
    swap_kb = (int(ready["swaptotal_kB"]) - int(ready["swapfree_kB"])) if ready else None
    mark("start_state_%d" % i, extra="used_kib=%s swap_used_kB=%s memavail_kB=%s headroom_old_max_kib=%s" % (
        used, swap_kb, ready.get("memavail_kB"), CAP - int(used) if used.isdigit() else None))
    if mode == "start":
        tw0 = time.monotonic()
        xs.write("", key(d, "hotplug-max"), str(RAISE))
        tw1 = time.monotonic()
        p.stdin.write("go\n")
        p.stdin.flush()
        tgo = time.monotonic()
        p.stdin.close()
        started = p.stdout.readline().strip()
        tack = time.monotonic()
        mark("grow_begin_%d" % i, tw0)
        mark("raise_%d" % i, tw0, "write_end_mono=%.6f hotplug-max=%d" % (tw1, RAISE))
        mark("go_%d" % i, tgo)
        mark("started_%d" % i, tack, "guest_%s go_to_ack_s=%.6f raise_to_ack_s=%.6f" % (
            started.replace(" ", "_"), tack - tgo, tack - tw0))
    else:
        tgo = time.monotonic()
        p.stdin.write("go\n")
        p.stdin.flush()
        p.stdin.close()
        started = p.stdout.readline().strip()
        tack = time.monotonic()
        mark("grow_begin_%d" % i, tgo)
        mark("started_%d" % i, tack, "guest_%s go_to_ack_s=%.6f" % (started.replace(" ", "_"), tack - tgo))
        used, deadline = None, time.monotonic() + 15
        while time.monotonic() < deadline:
            used = read_int(d, "meminfo")
            if used is not None and used >= CAP + SHORT_MIB * 1024:
                break
            time.sleep(0.01)
        tw0 = time.monotonic()
        xs.write("", key(d, "hotplug-max"), str(RAISE))
        tw1 = time.monotonic()
        mark("raise_%d" % i, tw0, "write_end_mono=%.6f hotplug-max=%d trigger_used_kib=%s since_go_s=%.3f" % (
            tw1, RAISE, used, tw0 - tgo))
    out = p.stdout.read()
    rc = p.wait()
    mark("grow_end_%d" % i, extra="%s qvm_run_rc=%d" % (" ".join(out.split()), rc))
    time.sleep(AFTER_S)


def main():
    k, mode = int(sys.argv[1]), sys.argv[2]
    assert mode in ("start", "short")
    d = int(subprocess.run(["xl", "domid", GROWER], capture_output=True, text=True, check=True).stdout)
    mark("act_start", extra="mode=%s k=%d grower_domid=%d cap_kib=%d raise_kib=%d %s" % (mode, k, d, CAP, RAISE, state(d)))
    time.sleep(FIRST_SLEEP_S)
    for i in range(1, k + 1):
        repeat(i, d, mode)
    swap_reset(d, "final")
    xs.write("", key(d, "hotplug-max"), str(CAP))
    mark("cap_final", extra="hotplug-max=%d" % CAP)
    settle(d, "final")


main()
