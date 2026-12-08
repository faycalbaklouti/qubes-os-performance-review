# Extra verification for the qrexec-agent changes of the vm-idle work (not part of
# the upstream commits). Prints RESULT lines; the asserts are only sanity bounds.
import getpass
import os
import random
import signal
import struct
import time

import psutil

from qrexec.tests.socket import qrexec
from qrexec.tests.socket import util
import qrexec.tests.socket.agent as A

TERM = 1 << (signal.SIGTERM - 1)
CHLD = 1 << (signal.SIGCHLD - 1)


def sigfield(pid, field):
    with open("/proc/%d/status" % pid) as f:
        for line in f:
            if line.startswith(field + ":"):
                return int(line.split()[1], 16)
    raise ValueError(field)


def wait_dead(proc, timeout):
    """True once proc has exited (gone or a zombie not yet reaped)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            if proc.status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.05)
    return False


class TestVmIdleExtra(A.TestAgentBase):
    execute_qubesrpc = A.TestAgentExecQubesRpc.execute_qubesrpc

    def ctxsw(self, seconds):
        p = psutil.Process(self.agent.pid)
        before = sum(p.num_ctx_switches())
        time.sleep(seconds)
        return sum(p.num_ctx_switches()) - before

    def test_idle_ctxsw_10s(self):
        self.start_agent()
        self.connect_dom0()
        time.sleep(1)
        print("RESULT idle agent context switches in 10 s:", self.ctxsw(10))

    def test_sigterm_idle_random(self):
        lat = []
        for _ in range(25):
            self.agent = None
            self.dom0 = None
            self.start_agent()
            dom0 = self.connect_dom0()
            time.sleep(random.uniform(0.05, 1.3))
            t = time.monotonic()
            self.agent.terminate()
            self.agent.wait(timeout=3)
            lat.append(time.monotonic() - t)
            dom0.close()
            self.agent = None
            self.dom0 = None
            for f in os.listdir(self.tempdir):
                if f.startswith("vchan") or f == "agent.sock":
                    os.unlink(os.path.join(self.tempdir, f))
        print(
            "RESULT SIGTERM to idle agent, 25 random times: max %.1f ms, mean %.1f ms"
            % (max(lat) * 1e3, sum(lat) / len(lat) * 1e3)
        )

    def test_sigterm_with_pending_trigger(self):
        self.start_agent()
        self.connect_dom0()
        self.connect_client()
        time.sleep(0.3)
        t = time.monotonic()
        self.agent.terminate()
        self.agent.wait(timeout=3)
        print(
            "RESULT SIGTERM with a pending trigger client: %.1f ms"
            % ((time.monotonic() - t) * 1e3)
        )
        self.agent = None

    def test_trigger_timeout_precision(self):
        self.start_agent()
        self.connect_dom0()
        c = self.connect_client()
        c.conn.settimeout(8)
        t = time.monotonic()
        self.assertEqual(c.recvall(1), b"")
        d = time.monotonic() - t
        print("RESULT incomplete trigger closed after %.3f s" % d)
        self.assertGreaterEqual(d, 4.9)
        self.assertLessEqual(d, 6.1)

    def test_two_staggered_triggers(self):
        self.start_agent()
        self.connect_dom0()
        c1 = self.connect_client()
        t1 = time.monotonic()
        time.sleep(2.5)
        c2 = self.connect_client()
        t2 = time.monotonic()
        c1.conn.settimeout(8)
        c2.conn.settimeout(8)
        self.assertEqual(c1.recvall(1), b"")
        d1 = time.monotonic() - t1
        self.assertEqual(c2.recvall(1), b"")
        d2 = time.monotonic() - t2
        print("RESULT staggered triggers closed after %.3f s and %.3f s" % (d1, d2))
        time.sleep(0.5)
        print("RESULT context switches in 3 s after both expired:", self.ctxsw(3))

    def test_child_reaped_when_idle(self):
        self.make_executable_service("rpc", "qubes.Service", "#!/bin/sh\nexit 3\n")
        target, dom0 = self.execute_qubesrpc("qubes.Service", "domX")
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        dom0.conn.settimeout(2)
        t = time.monotonic()
        self.check_dom0(dom0)
        print(
            "RESULT MSG_CONNECTION_TERMINATED %.1f ms after the service output ended"
            % ((time.monotonic() - t) * 1e3)
        )

    def test_exec_cmdline_children_masks(self):
        self.make_executable_service(
            "rpc", "qubes.Service", "#!/bin/sh\nread -r line || :\n"
        )
        target, dom0 = self.execute_qubesrpc("qubes.Service", "domX")
        agent = psutil.Process(self.agent.pid)
        procs = {}

        def started():
            procs.clear()
            for p in agent.children(recursive=True):
                try:
                    procs.setdefault(p.name(), p)
                except psutil.NoSuchProcess:
                    pass
            return "logger" in procs and "qubes.Service" in procs

        util.wait_until(started, "service", n_tries=50)
        for name, p in sorted(procs.items()):
            blk = sigfield(p.pid, "SigBlk")
            cgt = sigfield(p.pid, "SigCgt")
            print(
                "RESULT MSG_EXEC_CMDLINE %-14s SigBlk=%#x SIGTERM blocked=%s caught=%s"
                % (name, blk, bool(blk & TERM), bool(cgt & TERM))
            )
        logger = procs["logger"]
        logger.terminate()
        print(
            "RESULT MSG_EXEC_CMDLINE logger exited on SIGTERM: %s"
            % wait_dead(logger, 2)
        )
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        self.check_dom0(dom0)

    def test_data_process_mask_while_connecting(self):
        # The data handling process waits in poll() (not ppoll()) for the data
        # vchan, so /proc shows its real signal mask at that point.
        self.make_executable_service(
            "rpc", "qubes.Service", "#!/bin/sh\nread -r line || :\n"
        )
        self.start_agent()
        dom0 = self.connect_dom0()
        user = getpass.getuser()
        cmdline = "{}:QUBESRPC qubes.Service domX\0".format(user).encode()
        dom0.send_message(
            qrexec.MSG_EXEC_CMDLINE,
            struct.pack("<LL", self.target_domain, self.target_port) + cmdline,
        )
        agent = psutil.Process(self.agent.pid)
        util.wait_until(lambda: agent.children(), "data process", n_tries=50)
        time.sleep(0.5)
        [data] = agent.children()
        blk = sigfield(data.pid, "SigBlk")
        cgt = sigfield(data.pid, "SigCgt")
        print(
            "RESULT data process while connecting: SigBlk=%#x SIGTERM blocked=%s caught=%s"
            % (blk, bool(blk & TERM), bool(cgt & TERM))
        )
        target = self.connect_target()
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        self.check_dom0(dom0)

    def test_just_exec_logger_mask(self):
        pidfile = os.path.join(self.tempdir, "service.pid")
        self.make_executable_service(
            "rpc",
            "qubes.Service",
            "#!/bin/sh\necho $$ > %s\nexec sleep 3\n" % pidfile,
        )
        self.start_agent()
        dom0 = self.connect_dom0()
        user = getpass.getuser().encode("ascii")
        dom0.send_message(
            qrexec.MSG_JUST_EXEC,
            struct.pack("<LL", self.target_domain, self.target_port)
            + user
            + b":QUBESRPC qubes.Service domX\0",
        )
        target = self.connect_target()
        target.recv_all_messages()
        self.check_dom0(dom0)
        util.wait_until(lambda: os.path.exists(pidfile), "pidfile", n_tries=50)
        time.sleep(0.3)
        with open(pidfile) as f:
            service = psutil.Process(int(f.read()))
        [logger] = [p for p in service.children() if p.name() == "logger"]
        blk = sigfield(logger.pid, "SigBlk")
        print(
            "RESULT MSG_JUST_EXEC logger SigBlk=%#x SIGTERM blocked=%s"
            % (blk, bool(blk & TERM))
        )
        logger.terminate()
        dead = wait_dead(logger, 2)
        print("RESULT MSG_JUST_EXEC logger exited on SIGTERM: %s" % dead)
        if not dead:
            logger.kill()
        service.kill()
