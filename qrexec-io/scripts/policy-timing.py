#!/usr/bin/python3
# Lab only (dom0), read-only: time qrexec policy evaluation (just_evaluate=yes, nothing is
# executed) and the qubesd internal.GetSystemInfo call that the policy daemon makes per request.
import socket, time, statistics, json, sys
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
def policy_eval(src, tgt, svc):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect("/run/qubes/policy.sock")
    s.sendall(("source=%s\nintended_target=%s\nservice_and_arg=%s\nassume_yes_for_ask=yes\njust_evaluate=yes\n\n" % (src, tgt, svc)).encode())
    out = b""
    while True:
        d = s.recv(4096)
        if not d: break
        out += d
    s.close()
    return out
def sysinfo():
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect("/var/run/qubesd.internal.sock")
    s.sendall(b"internal.GetSystemInfo+ dom0 name dom0\0")
    s.shutdown(socket.SHUT_WR)
    out = s.makefile("rb").read()
    s.close()
    return out
def bench(name, f):
    xs = []
    for i in range(N):
        t = time.perf_counter(); r = f(); xs.append((time.perf_counter() - t) * 1000)
    xs.sort()
    print("%-45s n=%d median %.2f ms p10 %.2f p90 %.2f  (%s)" % (name, N, statistics.median(xs), xs[N // 10], xs[N * 9 // 10], r))
si = sysinfo()
print("GetSystemInfo reply: %d bytes, %d domains" % (len(si), len(json.loads(si[2:].decode())["domains"])))
bench("qubesd internal.GetSystemInfo", lambda: len(sysinfo()))
bench("policy eval qubes.GetDate pb-qrx-1->dom0", lambda: policy_eval("pb-qrx-1", "dom0", "qubes.GetDate").decode().strip().replace("\n", " ")[:60])
bench("policy eval qubes.Filecopy pb-qrx-1->pb-qrx-2", lambda: policy_eval("pb-qrx-1", "pb-qrx-2", "qubes.Filecopy").decode().strip().replace("\n", " ")[:60])
