#!/usr/bin/python3
# pb-dom0mgmt: time raw read-only Admin API calls on /var/run/qubesd.sock (dom0 local, no qrexec)
# usage: apitime.py N method dest [arg]
import socket, sys, time, statistics


def call(method, dest, arg=''):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect('/var/run/qubesd.sock')
    s.sendall(('%s+%s dom0 name %s\0' % (method, arg, dest)).encode())
    s.shutdown(socket.SHUT_WR)
    data = b''
    while True:
        d = s.recv(65536)
        if not d:
            break
        data += d
    s.close()
    return data


n = int(sys.argv[1])
method, dest = sys.argv[2], sys.argv[3]
arg = sys.argv[4] if len(sys.argv) > 4 else ''
ts = []
for i in range(n):
    t0 = time.perf_counter()
    r = call(method, dest, arg)
    ts.append((time.perf_counter() - t0) * 1000)
print('%-28s %-14s n=%d median=%.2f ms min=%.2f max=%.2f resp=%dB status=%r' % (
    method, dest, n, statistics.median(ts), min(ts), max(ts), len(r), r[:2]))
