# Adversarial checks for the vm-idle qrexec-agent change (verifier: fable).
# Not part of the patch. Prints "RESULT ..." lines to compare trees.
import getpass
import os
import random
import select
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time

import psutil

from qrexec.tests.socket import qrexec
from qrexec.tests.socket import util
import qrexec.tests.socket.agent as A

SHIM = os.environ.get("FABLE_SHIM")
FLOOD = (
    "import socket,sys\np=sys.argv[1]\n"
    "while True:\n"
    "    try:\n"
    "        s=socket.socket(socket.AF_UNIX); s.connect(p); s.close()\n"
    "    except OSError:\n"
    "        pass\n"
)


def R(*a):
    print("RESULT", *a, flush=True)


def stat(pid):
    p = psutil.Process(pid)
    c = p.num_ctx_switches()
    t = p.cpu_times()
    return c.voluntary + c.involuntary, t.user + t.system


def syscall(pid):
    """(syscall nr, nfds, timeout pointer is NULL) of the main thread"""
    for _ in range(50):
        try:
            with open(f"/proc/{pid}/syscall") as f:
                fields = f.read().split()
            if fields[0] == "271":
                return "ppoll nfds=%d timeout=%s" % (
                    int(fields[2], 16),
                    "NULL" if int(fields[3], 16) == 0 else "set",
                )
        except (OSError, ValueError, IndexError):
            pass
        time.sleep(0.01)
    return "not-in-ppoll(%s)" % fields[0]


def sig_fields(pid):
    out = {}
    with open("/proc/%d/status" % pid) as f:
        for line in f:
            key = line.split(":")[0]
            if key in ("SigBlk", "SigIgn", "SigCgt"):
                out[key] = int(line.split()[1], 16)
    return "SigBlk=%#x SigIgn=%#x SigCgt=%#x" % (
        out["SigBlk"], out["SigIgn"], out["SigCgt"])


class TestFable(A.TestAgentBase):
    def fresh(self):
        """new tempdir + agent + dom0 (for repeated trials in one test)"""
        if self.agent is not None:
            if self.agent.poll() is None:
                self.agent.kill()
            self.agent.wait()
            self.agent = None
        if self.dom0 is not None:
            self.dom0.close()
            self.dom0 = None
        self.tempdir = tempfile.mkdtemp()
        for d in ("local-rpc", "rpc", "rpc-config"):
            os.mkdir(os.path.join(self.tempdir, d))
        self.addCleanup(shutil.rmtree, self.tempdir, True)
        self.start_agent()
        return self.connect_dom0()

    def stop_agent(self):
        if self.agent:
            if self.agent.poll() is None:
                self.agent.terminate()
                try:
                    self.agent.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    R("TEARDOWN agent ignored SIGTERM for 5 s, SIGKILL")
                    self.agent.kill()
                    self.agent.wait()
            self.agent = None

    def raw_client(self):
        s = socket.socket(socket.AF_UNIX)
        s.connect(os.path.join(self.tempdir, "agent.sock"))
        self.addCleanup(s.close)
        return s, time.monotonic()

    @staticmethod
    def wait_eof(entries, limit=9.0):
        """entries: {name: (sock, t0)} -> {name: seconds until EOF}"""
        out = {}
        pending = dict(entries)
        end = time.monotonic() + limit
        while pending and time.monotonic() < end:
            socks = {s: n for n, (s, _) in pending.items()}
            r, _, _ = select.select(list(socks), [], [], 0.5)
            now = time.monotonic()
            for s in r:
                name = socks[s]
                try:
                    data = s.recv(16)
                except ConnectionResetError:
                    data = b""
                if data == b"":
                    out[name] = now - pending[name][1]
                    del pending[name]
        for name in pending:
            out[name] = None
        return out

    def trigger_request(self, service=b"qubes.ServiceName"):
        params = struct.pack("<64s64s32s", b"", b"target", b"SOCKET") + service + b"\0"
        return struct.pack("<LL", qrexec.MSG_TRIGGER_SERVICE4, len(params)) + params

    # ---- A: trigger-request timeouts fire on time, no busy loop
    def test_a_trigger_timeouts(self):
        self.start_agent()
        dom0 = self.connect_dom0()
        dom0.conn.settimeout(5)
        pid = self.agent.pid
        time.sleep(0.5)
        R("A idle state:", syscall(pid))
        c0 = stat(pid)
        cl = {}
        cl["a(silent)"] = self.raw_client()
        time.sleep(0.2)
        R("A one pending client:", syscall(pid))
        time.sleep(0.8)
        # a complete request while another one is pending must be served at once
        d, _ = self.raw_client()
        t = time.monotonic()
        d.sendall(self.trigger_request())
        mtype, _data = dom0.recv_message()
        R("A complete request forwarded after %.1f ms (type ok=%s)" % (
            (time.monotonic() - t) * 1e3, mtype == qrexec.MSG_TRIGGER_SERVICE4))
        time.sleep(0.5)
        cl["b(4 bytes at +1s)"] = self.raw_client()
        time.sleep(1.0)
        cl["b(4 bytes at +1s)"][0].sendall(b"\x00\x00\x00\x00")
        time.sleep(0.5)
        cl["c(silent)"] = self.raw_client()
        res = self.wait_eof(cl)
        for name in sorted(res):
            R("A client %s closed after %s s" % (
                name, "NEVER" if res[name] is None else "%.3f" % res[name]))
        c1 = stat(pid)
        R("A agent ctx switches during the whole run: %d, cpu %.3f s" % (
            c1[0] - c0[0], c1[1] - c0[1]))
        time.sleep(0.3)
        R("A after all expired:", syscall(pid))
        c0 = stat(pid)
        time.sleep(3)
        c1 = stat(pid)
        R("A ctx switches in 3 s after expiry: %d" % (c1[0] - c0[0]))

    # ---- B: SIGTERM races (lost wakeup between the check and ppoll)
    def _sigterm_trials(self, label, n, prepare):
        lat = []
        hung = 0
        for i in range(n):
            self.fresh()
            prepare()
            t = time.monotonic()
            self.agent.send_signal(signal.SIGTERM)
            try:
                self.agent.wait(timeout=4)
                lat.append(time.monotonic() - t)
            except subprocess.TimeoutExpired:
                hung += 1
        lat.sort()
        R("B %s: n=%d hung(>4s)=%d max=%.1f ms median=%.1f ms over100ms=%d" % (
            label, n, hung, lat[-1] * 1e3 if lat else -1,
            lat[len(lat) // 2] * 1e3 if lat else -1,
            sum(1 for x in lat if x > 0.1)))

    def test_b_sigterm_races(self):
        n = int(os.environ.get("FABLE_N", "120"))
        rnd = random.Random(1234)

        def idle():
            time.sleep(0.05 + rnd.random() * 0.02)

        def after_connect():
            util.wait_until(
                lambda: os.path.exists(os.path.join(self.tempdir, "agent.sock")),
                "agent socket", n_tries=100, delay=0.01)
            self.raw_client()
            time.sleep(rnd.random() * 0.0006)

        def after_handshake():
            time.sleep(rnd.random() * 0.002)

        def after_refused():
            # a vchan message that the agent handles in the main loop
            self.dom0.send_message(
                qrexec.MSG_SERVICE_REFUSED, struct.pack("<32s", b"SOCKET9999"))
            time.sleep(rnd.random() * 0.0006)

        self._sigterm_trials("idle", 20, idle)
        self._sigterm_trials("right after handshake", n, after_handshake)
        self._sigterm_trials("right after trigger connect", n, after_connect)
        self._sigterm_trials("right after vchan message", n, after_refused)

    # ---- C: SIGTERM while local processes flood the trigger socket
    def test_c_sigterm_under_flood(self):
        self.start_agent()
        self.connect_dom0()
        path = os.path.join(self.tempdir, "agent.sock")
        nflood = int(os.environ.get("FABLE_FLOODERS", "6"))
        flooders = [
            subprocess.Popen([sys.executable, "-c", FLOOD, path])
            for _ in range(nflood)
        ]
        try:
            time.sleep(1.5)
            c0 = stat(self.agent.pid)
            time.sleep(1.0)
            c1 = stat(self.agent.pid)
            R("C flood: agent cpu %.0f%% of one core" % ((c1[1] - c0[1]) * 100))
            t = time.monotonic()
            self.agent.send_signal(signal.SIGTERM)
            try:
                self.agent.wait(timeout=10)
                R("C SIGTERM under flood (%d flooders): exit after %.1f ms" % (
                    nflood, (time.monotonic() - t) * 1e3))
                return
            except subprocess.TimeoutExpired:
                R("C SIGTERM under flood (%d flooders): NOT honoured within 10 s" % nflood)
        finally:
            for f in flooders:
                f.kill()
            for f in flooders:
                f.wait()
        t = time.monotonic()
        try:
            self.agent.wait(timeout=5)
            R("C after the flood stopped: exit after %.1f ms" % ((time.monotonic() - t) * 1e3))
        except subprocess.TimeoutExpired:
            R("C after the flood stopped: still running after 5 s")

    # ---- D: SIGCHLD wakeups: every finished service is reported promptly
    def test_d_service_burst(self):
        self.start_agent()
        dom0 = self.connect_dom0()
        dom0.conn.settimeout(6)
        user = getpass.getuser()
        n = int(os.environ.get("FABLE_N", "120"))
        lat = []
        lost = 0
        for i in range(n):
            self.target_port = 2000 + i
            dom0.send_message(
                qrexec.MSG_EXEC_CMDLINE,
                struct.pack("<LL", self.target_domain, self.target_port)
                + f"{user}:true\0".encode())
            target = self.connect_target()
            target.send_message(qrexec.MSG_DATA_STDIN, b"")
            target.recv_all_messages()
            t = time.monotonic()
            try:
                msg = dom0.recv_message()
                assert msg[0] == qrexec.MSG_CONNECTION_TERMINATED, msg
                lat.append(time.monotonic() - t)
            except socket.timeout:
                lost += 1
            target.close()
        lat.sort()
        R("D %d sequential services: lost(>6s)=%d max=%.1f ms median=%.2f ms over100ms=%d" % (
            n, lost, lat[-1] * 1e3, lat[len(lat) // 2] * 1e3,
            sum(1 for x in lat if x > 0.1)))

    # ---- E: vchan reported full (LD_PRELOAD shim on libvchan_buffer_space)
    def test_e_vchan_full(self):
        if not SHIM:
            self.skipTest("FABLE_SHIM not set")
        flag = os.path.join(self.tempdir, "full.flag")
        os.environ["LD_PRELOAD"] = SHIM
        os.environ["FABLE_FULL_FLAG"] = flag
        try:
            self.start_agent()
        finally:
            del os.environ["LD_PRELOAD"]
        dom0 = self.connect_dom0()
        dom0.conn.settimeout(3)
        pid = self.agent.pid
        time.sleep(0.3)
        cl = {"x(before full)": self.raw_client()}
        time.sleep(0.3)
        open(flag, "w").close()
        cl["y(wakes the loop into full state)"] = self.raw_client()
        time.sleep(0.3)
        R("E full, 2 pending clients:", syscall(pid))
        # a complete request sent while full must not be forwarded
        z, _ = self.raw_client()
        z.sendall(self.trigger_request())
        try:
            dom0.recv_message()
            R("E request forwarded while full: YES (unexpected)")
        except socket.timeout:
            R("E request forwarded while full: no")
        res = self.wait_eof(cl)
        for name in sorted(res):
            R("E client %s closed after %s s" % (
                name, "NEVER" if res[name] is None else "%.3f" % res[name]))
        time.sleep(0.3)
        R("E full, nothing pending:", syscall(pid))
        c0 = stat(pid)
        time.sleep(3)
        c1 = stat(pid)
        R("E ctx switches in 3 s while full and idle: %d" % (c1[0] - c0[0]))
        # space again + a vchan event (stands for the peer's notification)
        os.unlink(flag)
        t = time.monotonic()
        dom0.send_message(
            qrexec.MSG_SERVICE_REFUSED, struct.pack("<32s", b"SOCKET9999"))
        try:
            mtype, _ = dom0.recv_message()
            R("E after space + vchan event: queued request forwarded after %.1f ms (type ok=%s)" % (
                (time.monotonic() - t) * 1e3, mtype == qrexec.MSG_TRIGGER_SERVICE4))
        except socket.timeout:
            R("E after space + vchan event: queued request NOT forwarded in 3 s")
        # SIGTERM while full
        open(flag, "w").close()
        self.raw_client()
        time.sleep(0.3)
        R("E full again:", syscall(pid))
        t = time.monotonic()
        self.agent.send_signal(signal.SIGTERM)
        try:
            self.agent.wait(timeout=4)
            R("E SIGTERM while full: exit after %.1f ms" % ((time.monotonic() - t) * 1e3))
        except subprocess.TimeoutExpired:
            R("E SIGTERM while full: NOT honoured in 4 s")

    # ---- F: fork-server path (handle_new_process() is shared with it)
    def test_f_fork_server_children(self):
        self.make_executable_service(
            "rpc", "qubes.Service", "#!/bin/sh\nread -r line || :\n")
        fs_sock = os.path.join(self.tempdir, "fork-server.sock")
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = os.path.join(A.ROOT_PATH, "libqrexec")
        env["VCHAN_DOMAIN"] = str(self.domain)
        env["VCHAN_SOCKET_DIR"] = self.tempdir
        env["QREXEC_SERVICE_PATH"] = ":".join(
            os.path.join(self.tempdir, d) for d in ("local-rpc", "rpc"))
        env["QUBES_RPC_CONFIG_PATH"] = os.path.join(self.tempdir, "rpc-config")
        subprocess.check_call(
            [os.path.join(A.ROOT_PATH, "agent", "qrexec-fork-server"), fs_sock],
            env=env)
        [fs] = [p for p in psutil.process_iter(["cmdline"])
                if p.info["cmdline"] and fs_sock in p.info["cmdline"]]
        self.addCleanup(fs.kill)
        self.agent = subprocess.Popen(
            [os.path.join(A.ROOT_PATH, "agent", "qrexec-agent"),
             "--fork-server-socket=" + fs_sock,
             "--agent-socket=" + os.path.join(self.tempdir, "agent.sock")],
            env=env)
        self.addCleanup(self.stop_agent)
        dom0 = self.connect_dom0()
        user = getpass.getuser()
        dom0.send_message(
            qrexec.MSG_EXEC_CMDLINE,
            struct.pack("<LL", self.target_domain, self.target_port)
            + f"{user}:QUBESRPC qubes.Service domX\0".encode())
        target = self.connect_target()
        procs = {}

        def started():
            procs.clear()
            for p in fs.children(recursive=True):
                try:
                    procs.setdefault(p.name(), p)
                except psutil.NoSuchProcess:
                    pass
            return "qubes.Service" in procs and "logger" in procs

        util.wait_until(started, "fork server children", n_tries=50)
        time.sleep(0.3)
        R("F agent children:", len(psutil.Process(self.agent.pid).children()))
        R("F fork-server:", sig_fields(fs.pid))
        for name in sorted(procs):
            R("F fork-server child %s:" % name, sig_fields(procs[name].pid))
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        self.check_dom0(dom0)
