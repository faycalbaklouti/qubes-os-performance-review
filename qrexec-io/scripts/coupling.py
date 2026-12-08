#!/usr/bin/python3
# Lab only (dom0): latency of qrexec policy evaluation (just_evaluate=yes, nothing executed)
# while qubesd is busy shutting down and removing the throwaway qube. The policy daemon asks
# qubesd (internal.GetSystemInfo) synchronously for every request.
import socket, time, subprocess, threading, statistics, sys
VM = sys.argv[1]
lat = []  # (t_since_start, ms)
stop = False
t0 = time.monotonic()
def ev():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect("/run/qubes/policy.sock")
    s.sendall(b"source=sys-net\nintended_target=@default\nservice_and_arg=qubes.GetDate\nassume_yes_for_ask=yes\njust_evaluate=yes\n\n")
    while s.recv(4096): pass
    s.close()
def loop():
    while not stop:
        a = time.monotonic(); ev(); b = time.monotonic()
        lat.append((a - t0, (b - a) * 1000))
        time.sleep(0.02)
th = threading.Thread(target=loop); th.start()
time.sleep(5)
events = []
for name, cmd in (("shutdown", ["qvm-shutdown", "--wait", VM]), ("remove", ["qvm-remove", "-f", VM])):
    a = time.monotonic() - t0
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True)
    events.append((name, a, time.monotonic() - t0, r.returncode))
time.sleep(5)
stop = True; th.join()
def stats(sel):
    xs = sorted(ms for _, ms in sel)
    return "n=%d median %.1f p99 %.1f max %.1f ms" % (len(xs), statistics.median(xs), xs[int(len(xs) * 0.99) - 1], xs[-1]) if xs else "n=0"
print("idle (first 5 s):", stats([x for x in lat if x[0] < 5]))
for name, a, b, rc in events:
    print("%s (rc %d, %.1f s .. %.1f s): %s" % (name, rc, a, b, stats([x for x in lat if a <= x[0] <= b])))
slow = [(round(t, 1), round(ms)) for t, ms in lat if ms > 100]
print("requests > 100 ms (t s, ms):", slow[:20], "... total", len(slow))
