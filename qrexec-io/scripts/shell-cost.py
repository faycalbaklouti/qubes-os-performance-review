#!/usr/bin/python3
# Lab/real hardware: cost of a login shell (sh -lc) against a plain shell (sh -c), with a
# minimal environment like the one PAM gives to qrexec services.
import subprocess, time, statistics, os, pwd, sys
N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
pw = pwd.getpwuid(os.getuid())
env = {"PATH": "/usr/local/bin:/usr/bin", "HOME": pw.pw_dir, "USER": pw.pw_name, "LOGNAME": pw.pw_name, "SHELL": pw.pw_shell}
def t(cmd):
    xs = []
    for i in range(N):
        s = time.perf_counter(); subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); xs.append((time.perf_counter() - s) * 1000)
    xs.sort(); return "median %6.1f ms  p10 %6.1f  p90 %6.1f" % (statistics.median(xs), xs[N // 10], xs[N * 9 // 10])
print("user=%s  sh -c true : %s" % (pw.pw_name, t(["/bin/sh", "-c", "true"])))
print("user=%s  sh -lc true: %s" % (pw.pw_name, t(["/bin/sh", "-lc", "true"])))
