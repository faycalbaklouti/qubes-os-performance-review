#!/usr/bin/python3
"""Measure qubesd event-loop responsiveness (read-only admin call).

usage: qping.py OUTFILE SECONDS [INTERVAL_S]
Sends admin.vm.property.Get dom0 'label' over /var/run/qubesd.sock in a loop
and logs every round-trip time (wall-clock start, rtt). Stops early when
OUTFILE.stop exists.
"""
import os
import socket
import sys
import time

out, secs = sys.argv[1], float(sys.argv[2])
interval = float(sys.argv[3]) if len(sys.argv) > 3 else 0.02
msg = b"admin.vm.property.Get+label dom0 name dom0\0"
end = time.time() + secs
with open(out, "w") as f:
    while time.time() < end and not os.path.exists(out + ".stop"):
        t = time.time()
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.connect("/var/run/qubesd.sock")
        s.sendall(msg)
        s.shutdown(socket.SHUT_WR)
        data = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
        s.close()
        rtt = time.time() - t
        f.write("%.3f %.4f %s\n" % (t, rtt, "ok" if data.startswith(b"0\0") else "err"))
        time.sleep(interval)
