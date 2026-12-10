#!/usr/bin/env python3
"""Fake Qubes dom0 for the kit's dry run (no Xen). Multi-call: dispatches on
argv[0] (qvm-ls, xl, xenpm, insmod, ...). State lives under $FAKE (default
/fake). `fakexen.py --init` builds the tree, `fakexen.py --ticker` advances the
counters: every fake ring thread gets 9.6 context switches/s unless the loaded
module is the patched one (0/s), and xenpm residencies follow the wake rate.
This only exercises the kit's plumbing and analysis; it proves nothing about
the kernel."""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import time

FAKE = os.environ.get("FAKE", "/fake")
P, S, ST = f"{FAKE}/proc", f"{FAKE}/sys", f"{FAKE}/state"
KVER = os.environ.get("KVER", "6.18.64-1.qubes.fc41.x86_64")
KIT = os.environ.get("KIT", "/kit")
NCPU = 8
DOM0_VCPUS = 4


class Lock:
    def __enter__(self):
        self.fh = open(f"{ST}/lock", "w")
        fcntl.flock(self.fh, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()


def load():
    with open(f"{ST}/state.json") as fh:
        return json.load(fh)


def save(s):
    tmp = f"{ST}/state.json.tmp"
    with open(tmp, "w") as fh:
        json.dump(s, fh)
    os.replace(tmp, f"{ST}/state.json")


def wr(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def dmesg_add(msg):
    with open(f"{ST}/dmesg", "a") as fh:
        fh.write("[%12.6f] %s\n" % (time.monotonic(), msg))


def load_module(version, taint):
    d = f"{S}/module/xen_blkback"
    os.makedirs(f"{d}/parameters", exist_ok=True)
    for k, v in {"max_buffer_pages": 1024, "max_persistent_grants": 1056,
                 "persistent_grant_unused_seconds": 60, "log_stats": 0, "max_queues": DOM0_VCPUS,
                 "max_ring_page_order": 4, "buffer_squeeze_duration_ms": 10, "feature_persistent": "Y"}.items():
        wr(f"{d}/parameters/{k}", f"{v}\n")
    wr(f"{d}/taint", taint + "\n")
    if version:
        wr(f"{d}/version", version + "\n")
    elif os.path.exists(f"{d}/version"):
        os.remove(f"{d}/version")
    dmesg_add(f"xen_blkback loaded ({version or 'distro'})")


def ring_threads(s, name, start):
    q = s["qubes"][name]
    nq = min(int(q.get("vcpus", 2)), 4, DOM0_VCPUS)
    for dev in ("xvda", "xvdb", "xvdc", "xvdd"):
        for r in range(nq):
            pid = s["next_pid"]
            s["next_pid"] += 1
            d = f"{P}/{pid}"
            if start:
                comm = f"{q['domid']}.{dev}-{r}"
                wr(f"{d}/comm", comm + "\n")
                wr(f"{d}/stat", f"{pid} ({comm}) S 2 0 0 0\n")
                wr(f"{d}/status", f"Name:\t{comm}\nvoluntary_ctxt_switches:\t0\nnonvoluntary_ctxt_switches:\t0\n")
                wr(f"{d}/schedstat", "0 0 0\n")
                wr(f"{d}/wchan", "xen_blkif_schedule\n")
                s["rings"][str(pid)] = {"dom": q["domid"], "cs": 0.0}


def stop_qube(s, name):
    q = s["qubes"].get(name)
    if not q or not q.get("running"):
        return
    for pid, r in list(s["rings"].items()):
        if r["dom"] == q["domid"]:
            shutil.rmtree(f"{P}/{pid}", ignore_errors=True)
            del s["rings"][pid]
    q["running"] = False
    q["domid"] = None


def init():
    shutil.rmtree(FAKE, ignore_errors=True)
    for d in (P, S, ST, f"{P}/2", f"{P}/sys/kernel", f"{P}/sys/vm", f"{S}/kernel/tracing"):
        os.makedirs(d, exist_ok=True)
    wr(f"{P}/2/comm", "kthreadd\n")
    wr(f"{P}/2/stat", "2 (kthreadd) S 0 0 0 0\n")
    wr(f"{P}/uptime", "1000.00 4000.00\n")
    wr(f"{P}/cmdline", "placeholder root=/dev/mapper/qubes_dom0-root ro rhgb\n")
    wr(f"{P}/cpuinfo", "".join(f"processor\t: {i}\n\n" for i in range(DOM0_VCPUS)))
    wr(f"{P}/sys/kernel/tainted", "0\n")
    wr(f"{P}/sys/vm/drop_caches", "0\n")
    wr(f"{P}/meminfo", "MemTotal: 4000000 kB\nMemAvailable: 2500000 kB\n")
    wr(f"{P}/vmstat", "slabs_scanned 1000\npgscan_kswapd 10\n")
    wr(f"{P}/modules", "xen_blkback 69632 0 - Live 0x0000000000000000\n")
    wr(f"{S}/module/module/parameters/sig_enforce", "N\n")
    wr(f"{S}/kernel/security/lockdown", "[none] integrity confidentiality\n")
    wr(f"{S}/power/state", "freeze mem\n")
    wr(f"{S}/power/mem_sleep", "s2idle [deep]\n")
    wr(f"{S}/power/pm_test", "[none] core processors platform devices freezer\n")
    wr(f"{S}/firmware/acpi/tables/DSDT", "DSDT....._S3_....\n")
    wr(f"{S}/class/dmi/id/sys_vendor", "FakeVendor\n")
    wr(f"{S}/class/dmi/id/product_name", "Fake Server 1U\n")
    t = f"{S}/kernel/tracing"
    for f, v in {"current_tracer": "nop", "tracing_on": "1", "set_ftrace_filter": "", "trace": "",
                 "available_tracers": "function nop"}.items():
        wr(f"{t}/{f}", v + ("\n" if v else ""))
    wr(f"{ST}/dmesg", "")
    s = {"qubes": {"dom0": {"running": True, "domid": 0, "vcpus": DOM0_VCPUS},
                   "sys-firewall": {"running": True, "domid": 1, "vcpus": 2, "template": "fedora-42-xfce"},
                   "fedora-42-xfce": {"running": False, "domid": None, "vcpus": 2}},
         "next_domid": 2, "next_pid": 3000, "rings": {}, "loops": [],
         "t0": time.time(), "cx": {str(c): {"C0": 0.0, "C1": 0.0, "C2": 0.0, "C3": 0.0, "pc2": 0.0, "pc6": 0.0} for c in range(NCPU)},
         "ctxt": 100000.0, "timer": [0.0] * DOM0_VCPUS}
    ring_threads(s, "sys-firewall", True)
    save(s)
    load_module(None, "")
    stat_files(s)


def stat_files(s):
    wr(f"{P}/stat", f"cpu  1 1 1 1\nctxt {int(s['ctxt'])}\n")
    hdr = "".join(f"       CPU{i}" for i in range(DOM0_VCPUS))
    timer = "".join(f" {int(v):10d}" for v in s["timer"])
    call = "".join(f" {int(v / 2):10d}" for v in s["timer"])
    wr(f"{P}/interrupts", f"{hdr}\n  48:{timer}  xen-percpu-virq      timer0\n  49:{call}  xen-percpu-ipi       callfuncsingle0\n")


def ticker():
    last = time.time()
    while True:
        time.sleep(0.1)
        with Lock():
            last = tick(last)


def tick(last):
    now = time.time()
    dt = now - last
    s = load()
    try:
        patched = open(f"{S}/module/xen_blkback/version").read().strip() == "bbkit-patched"
    except FileNotFoundError:
        patched = False
    rate = 0.0 if patched else 9.6
    for pid, r in s["rings"].items():
        r["cs"] += rate * dt
        d = f"{P}/{pid}"
        if os.path.isdir(d):
            wr(f"{d}/status", f"voluntary_ctxt_switches:\t{int(r['cs'])}\nnonvoluntary_ctxt_switches:\t0\n")
            wr(f"{d}/schedstat", f"{int(r['cs']) * 9660} {int(r['cs']) * 7150} {int(r['cs'])}\n")
    wakes = rate * len(s["rings"])
    s["ctxt"] += (5000 + wakes) * dt
    s["timer"] = [v + (100 + wakes / DOM0_VCPUS) * dt for v in s["timer"]]
    busy = min(0.9, 0.02 + wakes * 20e-6 / NCPU)
    deep = max(0.05, 0.85 - wakes / 3000.0)
    ms = dt * 1000.0
    for cx in s["cx"].values():
        cx["C0"] += ms * busy
        cx["C1"] += ms * (1 - busy) * (1 - deep) * 0.6
        cx["C2"] += ms * (1 - busy) * (1 - deep) * 0.4
        cx["C3"] += ms * (1 - busy) * deep
        cx["pc2"] += ms * (1 - busy) * 0.9
        cx["pc6"] += ms * (1 - busy) * deep * 0.8
    wr(f"{P}/uptime", "%.2f 0.00\n" % (1000 + now - s["t0"]))
    stat_files(s)
    save(s)
    return now


def main():
    me = os.path.basename(sys.argv[0])
    a = sys.argv[1:]
    if me == "fakexen.py":
        if a and a[0] == "--init":
            return init()
        if a and a[0] == "--ticker":
            return ticker()
        sys.exit("usage: fakexen.py --init|--ticker")
    if me == "xenpm" and a[:1] == ["start"]:
        time.sleep(float(a[1]))
        print(f"Elapsed time (ms): {int(float(a[1]) * 1000)}")
        return
    if me == "qvm-run" and a[-1].startswith("bash -s"):
        with Lock():
            vcpus = str(load()["qubes"][a[-2]].get("vcpus", 2))
        env = dict(os.environ, BBKIT_IO_DIR=f"{FAKE}/qubes/{a[-2]}/rw", OMP_NUM_THREADS=vcpus)
        sys.exit(subprocess.run(["bash", "-s"] + a[-1].split()[2:], env=env).returncode)
    if me == "systemd-run":
        return systemd_run(a)
    with Lock():
        dispatch(me, a)


def systemd_run(a):
    env, cmd, i = dict(os.environ), [], 0
    while i < len(a):
        if a[i] in ("-E", "-p", "--unit"):
            if a[i] == "-E":
                k, _, v = a[i + 1].partition("=")
                env[k] = v
            i += 2
        elif a[i].startswith("-"):
            i += 1
        else:
            cmd = a[i:]
            break
    if "--scope" in a:
        sys.exit(subprocess.run(cmd, env=env).returncode)
    subprocess.Popen(cmd, env=env, start_new_session=True, stdin=subprocess.DEVNULL)


def dispatch(me, a):
    s = load()
    q = s["qubes"]
    if me == "uname":
        print(KVER if a == ["-r"] else "Linux")
    elif me == "qvm-ls":
        names = [n for n, v in q.items() if v.get("running") or "--running" not in a]
        print("\n".join(sorted(names)))
    elif me == "qvm-check":
        n = a[-1]
        ok = n in q and ("--running" not in a or q[n].get("running"))
        sys.exit(0 if ok else 1)
    elif me == "qvm-create":
        n = a[-1]
        q[n] = {"running": False, "domid": None, "vcpus": 2, "features": {}}
        if "--template" in a:
            q[n]["template"] = a[a.index("--template") + 1]
        save(s)
    elif me in ("qvm-prefs", "qvm-features", "qvm-service"):
        n, k = a[0], a[1]
        store = q[n] if me == "qvm-prefs" else q[n].setdefault(me, {})
        if len(a) > 2:
            store[k] = a[2]
            save(s)
        else:
            print(store.get(k, "2" if k == "vcpus" else ""))
    elif me == "qubes-prefs":
        print("fedora-42-xfce")
    elif me == "qvm-start":
        n = a[-1]
        if not q[n].get("running"):
            q[n]["running"] = True
            q[n]["domid"] = s["next_domid"]
            s["next_domid"] += 1
            ring_threads(s, n, True)
            save(s)
    elif me in ("qvm-shutdown", "qvm-kill"):
        names = [x for x in q if x != "dom0"] if "--all" in a else [a[-1]]
        for n in names:
            stop_qube(s, n)
        save(s)
    elif me == "qvm-remove":
        n = a[-1]
        if q.get(n, {}).get("running"):
            sys.exit(f"{n} is running")
        q.pop(n, None)
        save(s)
    elif me == "qvm-run":
        n, cmd = a[-2], a[-1]
        if cmd == "nproc":
            print(q[n].get("vcpus", 2))
    elif me == "xl":
        if a[:1] == ["list"]:
            print("Name                                        ID   Mem VCPUs\tState\tTime(s)")
            for n, v in q.items():
                if v.get("running"):
                    print(f"{'Domain-0' if n == 'dom0' else n:40s} {v['domid']:5d}   400     {v.get('vcpus', 2)}     -b----       1.0")
        elif a[:1] == ["domid"]:
            v = q.get(a[1], {})
            if v.get("running"):
                print(v["domid"])
            else:
                sys.exit(1)
        elif a[:1] == ["info"]:
            print("xen_version            : 4.19.6\nxen_commandline        : placeholder dom0_mem=max:4096M\n"
                  f"nr_cpus                : {NCPU}\nfree_memory            : 30000")
            if "-n" in a:
                print("cpu_topology           :\ncpu:    core    socket     node")
                for c in range(NCPU):
                    print(f"  {c}:       {c}        0        0")
        elif a[:1] == ["dmesg"]:
            print("(XEN) ACPI sleep modes: S3")
    elif me == "xenpm":
        if a[:1] == ["get-cpuidle-states"]:
            for c, cx in s["cx"].items():
                print(f"cpu id               : {c}\ntotal C-states       : 4\nidle time(ms)        : {int(cx['C1'] + cx['C2'] + cx['C3'])}")
                for i, k in enumerate(("C0", "C1", "C2", "C3")):
                    print("C%-20d: transition [%20d]" % (i, int(cx[k] / 3)))
                    print("                       residency  [%20d ms]" % int(cx[k]))
                print("pc2                  : [%20d ms]" % int(cx["pc2"]))
                print("pc6                  : [%20d ms]\n" % int(cx["pc6"]))
    elif me == "xenstore-ls":
        for n, v in q.items():
            if v.get("running") and n != "dom0":
                print(f"/local/domain/0/backend/vbd/{v['domid']}/51712/state = \"4\"")
    elif me in ("xenstore-read", "xenstore-list"):
        sys.exit(1)
    elif me == "modprobe":
        if a[:1] == ["-c"]:
            return
        if os.path.isdir(f"{S}/module/xen_blkback"):
            return
        load_module(None, "")
    elif me == "insmod":
        if os.path.isdir(f"{S}/module/xen_blkback"):
            sys.exit("insmod: ERROR: could not insert module: File exists")
        ver = subprocess.run(["/usr/sbin/modinfo", "-F", "version", a[0]], capture_output=True, text=True).stdout.strip()
        load_module(ver, "OE")
        wr(f"{P}/sys/kernel/tainted", "12288\n")
    elif me == "rmmod":
        if s["rings"]:
            sys.exit("rmmod: ERROR: Module xen_blkback is in use")
        shutil.rmtree(f"{S}/module/xen_blkback", ignore_errors=True)
    elif me == "modinfo":
        if any(x.endswith(".ko") for x in a):
            os.execv("/usr/sbin/modinfo", ["modinfo"] + a)
        os.execv("/usr/sbin/modinfo", ["modinfo"] + a[:-1] + [f"{KIT}/modules/{KVER}/distro/xen-blkback.ko"])
    elif me == "dmesg":
        print(open(f"{ST}/dmesg").read(), end="")
    elif me == "losetup":
        if "--show" in a:
            s["loops"].append(a[-1])
            save(s)
            print(f"/dev/loop{len(s['loops']) + 6}")
    elif me == "systemctl":
        return
    elif me == "rpm":
        print(f"kernel-{KVER}\nxen-hypervisor-4.19.6-6.fc41.x86_64\nqubes-core-dom0-4.3.40-1.fc41.noarch")
    elif me == "ip":
        print("2: eth0    inet 10.0.0.2/24 brd 10.0.0.255 scope global eth0")
    else:
        sys.exit(f"fakexen: {me} not emulated")


if __name__ == "__main__":
    main()
