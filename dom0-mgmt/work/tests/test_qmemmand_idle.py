# pb-dom0mgmt: pytest - qmemmand's request-server thread must not wake up periodically when idle.
# Run with PYTHONPATH=<stub>:<qubes-core-admin checkout>
import logging.handlers
import sys
import threading
import time

import qubes.tools.qmemmand as qmemmand


class FakeXS:
    def watch(self, *_):
        pass

    def ls(self, *_):
        return []

    def read(self, *_):
        return None

    def read_watch(self):
        threading.Event().wait()  # block forever, like an idle xenstore watch


class FakeXC:
    def physinfo(self):
        return {'total_memory': 1024 * 1024, 'free_memory': 0}


def ctxsw(tid):
    with open('/proc/self/task/%d/status' % tid) as f:
        return sum(int(line.split()[1]) for line in f if 'ctxt_switches' in line)


def test_request_server_thread_sleeps_when_idle(tmp_path, monkeypatch):
    monkeypatch.setattr(qmemmand, 'SOCK_PATH', str(tmp_path / 'qmemman.sock'))
    monkeypatch.setattr(qmemmand.xen.lowlevel.xs, 'xs', FakeXS, raising=False)
    monkeypatch.setattr(qmemmand.qubes.qmemman.systemstate.xen.lowlevel.xc, 'xc', FakeXC, raising=False)
    monkeypatch.setattr(logging.handlers, 'SysLogHandler', lambda *a, **k: logging.NullHandler())
    monkeypatch.setattr(sys, 'argv', ['qmemmand', '--config', str(tmp_path / 'none.conf')])
    monkeypatch.setattr(sys, 'stdin', open('/dev/null'))
    threading.Thread(target=qmemmand.main, daemon=True).start()
    deadline = time.monotonic() + 5
    server = None
    while server is None and time.monotonic() < deadline:
        server = next((t for t in threading.enumerate() if 'serve_forever' in t.name), None)
        time.sleep(0.05)
    assert server is not None, 'qmemmand request server thread did not start'
    time.sleep(0.3)
    before = ctxsw(server.native_id)
    time.sleep(3.0)
    wakeups = ctxsw(server.native_id) - before
    # serve_forever(poll_interval=0.5) wakes ~6 times in 3 s; an event-driven server 0 times
    assert wakeups <= 1, 'idle request-server thread woke up %d times in 3 s' % wakeups
    # and it must still answer requests promptly
    import socket
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    c.settimeout(2)
    c.connect(qmemmand.SOCK_PATH)
    c.sendall(b'not-a-request')
    assert c.recv(64) == b'INVALID_ARG\n'
    c.close()
