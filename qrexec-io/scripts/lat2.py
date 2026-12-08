#!/usr/bin/python3
# Lab only (dom0): per-call latency of dom0-initiated qrexec calls into a throwaway qube.
# Variants are interleaved round by round (order rotated) so that lab noise hits all alike.
import subprocess, time, statistics, sys, json
VM = sys.argv[1]; N = int(sys.argv[2]); tag = sys.argv[3] if len(sys.argv) > 3 else ""
QC = "/usr/lib/qubes/qrexec-client"
variants_orig = [
    ("socket service (user)",        [QC, "-d", VM, "user:QUBESRPC test.Sock dom0"]),
    ("exec service, user, fork-server", [QC, "-d", VM, "user:QUBESRPC test.Echo dom0"]),
    ("exec service, user, PAM (nogui:)", [QC, "-d", VM, "user:nogui:QUBESRPC test.Echo dom0"]),
    ("exec service, root, PAM",      [QC, "-d", VM, "root:QUBESRPC test.Echo dom0"]),
    ("plain command 'true', user",   [QC, "-d", VM, "user:true"]),
    ("qvm-run -p --no-gui VM true",  ["qvm-run", "-p", "--no-gui", VM, "true"]),
]
variants = [
    ("svc no wait-for-session (fork-server)", [QC, "-d", VM, "user:QUBESRPC test.Echo dom0"]),
    ("svc wait-for-session=1 (fork-server)",  [QC, "-d", VM, "user:QUBESRPC test.EchoWfs dom0"]),
    ("qvm-run --no-gui --service test.Echo",   ["qvm-run", "-p", "--no-gui", "--service", VM, "test.Echo"]),
    ("qvm-run (gui) --service test.EchoWfs",   ["qvm-run", "-p", "--service", VM, "test.EchoWfs"]),
]
if "--only" in sys.argv:
    keep = sys.argv[sys.argv.index("--only") + 1].split(",")
    variants = [v for i, v in enumerate(variants) if str(i) in keep]
res = {name: [] for name, _ in variants}
fails = {name: 0 for name, _ in variants}
for r in range(N):
    k = r % len(variants)
    for name, cmd in variants[k:] + variants[:k]:
        t = time.perf_counter()
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
            ok = p.returncode == 0 and (b"test" in p.stdout or "true" in cmd[-1])
        except subprocess.TimeoutExpired:
            ok = False
        dt = (time.perf_counter() - t) * 1000
        if not ok:
            fails[name] += 1
        else:
            res[name].append(dt)
print("# %s %s N=%d per variant, interleaved; ms" % (time.strftime("%F %T"), tag, N))
for name, xs in res.items():
    s = sorted(xs) or [float('nan')]
    print("%-36s median %7.1f  p10 %7.1f  p90 %7.1f  fails %d" % (name, statistics.median(s), s[len(s)//10], s[len(s)*9//10], fails[name]))
