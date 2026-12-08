# Adversarial checks for the qrexec-agent idle-timeout patch (verify-vm-idle-fable).
import os, random, signal, time, unittest
import psutil
from qrexec.tests.socket import qrexec
import qrexec.tests.socket.agent as A
TestAgentBase = A.TestAgentBase


def sigblk(pid):
    with open("/proc/%d/status" % pid) as f:
        for line in f:
            if line.startswith("SigBlk:"):
                return int(line.split()[1], 16)


TERM = 1 << (signal.SIGTERM - 1)
CHLD = 1 << (signal.SIGCHLD - 1)


class TestVerify(TestAgentBase):
    execute_qubesrpc = A.TestAgentExecQubesRpc.execute_qubesrpc
    def test_idle_ctxsw(self):
        self.start_agent(); self.connect_dom0(); time.sleep(1)
        p = psutil.Process(self.agent.pid)
        b = sum(p.num_ctx_switches()); time.sleep(6); a = sum(p.num_ctx_switches())
        print("RESULT idle ctxsw in 6 s:", a - b)

    def test_child_sigmask(self):
        self.make_executable_service("rpc", "qubes.Service", "#!/bin/sh\nsleep 3\n")
        target, dom0 = self.execute_qubesrpc("qubes.Service", "domX")
        time.sleep(1)
        res = {}
        for c in psutil.Process(self.agent.pid).children(recursive=True):
            try:
                res[c.pid] = (c.name(), sigblk(c.pid))
            except Exception:
                pass
        for pid, (name, blk) in sorted(res.items()):
            print("RESULT child %-14s SigBlk=%#x TERM_blocked=%s CHLD_blocked=%s" % (name, blk, bool(blk & TERM), bool(blk & CHLD)))
        print("RESULT agent SigBlk=%#x" % sigblk(self.agent.pid))
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        self.check_dom0(dom0)
        bad = [v for v in res.values() if v[0] not in ("qrexec-agent",) and v[1] & TERM]
        self.assertEqual(bad, [], "exec()ed children inherit a blocked SIGTERM")

    def test_sigterm_idle(self):
        lat = []
        for i in range(25):
            self.agent = None; self.dom0 = None
            self.start_agent(); dom0 = self.connect_dom0()
            time.sleep(random.uniform(0.05, 1.3))
            t = time.monotonic(); self.agent.terminate()
            self.agent.wait(timeout=3); lat.append(time.monotonic() - t)
            self.assertFalse(os.path.exists(os.path.join(self.tempdir, "agent.sock")))
            dom0.close(); self.agent = None; self.dom0 = None
            for f in os.listdir(self.tempdir):
                if f.startswith("vchan"):
                    os.unlink(os.path.join(self.tempdir, f))
        print("RESULT sigterm latency ms: max %.1f mean %.1f" % (max(lat) * 1e3, sum(lat) / len(lat) * 1e3))

    def test_sigterm_with_pending_trigger(self):
        self.start_agent(); self.connect_dom0()
        c = self.connect_client(); time.sleep(0.3)
        t = time.monotonic(); self.agent.terminate(); self.agent.wait(timeout=3)
        print("RESULT sigterm w/ pending trigger ms: %.1f" % ((time.monotonic() - t) * 1e3)); self.agent = None

    def test_trigger_timeout_precision(self):
        self.start_agent(); self.connect_dom0()
        c = self.connect_client(); c.conn.settimeout(8)
        t = time.monotonic(); self.assertEqual(c.recvall(1), b"")
        d = time.monotonic() - t
        print("RESULT incomplete trigger closed after %.3f s" % d)
        self.assertGreaterEqual(d, 4.9); self.assertLessEqual(d, 6.1)

    def test_two_staggered_triggers(self):
        self.start_agent(); self.connect_dom0()
        c1 = self.connect_client(); t1 = time.monotonic(); time.sleep(2.5)
        c2 = self.connect_client(); t2 = time.monotonic()
        c1.conn.settimeout(8); c2.conn.settimeout(8)
        self.assertEqual(c1.recvall(1), b""); d1 = time.monotonic() - t1
        self.assertEqual(c2.recvall(1), b""); d2 = time.monotonic() - t2
        print("RESULT staggered triggers closed after %.3f s and %.3f s" % (d1, d2))
        self.assertLessEqual(d1, 6.1); self.assertLessEqual(d2, 6.1)
        p = psutil.Process(self.agent.pid); time.sleep(0.5)
        b = sum(p.num_ctx_switches()); time.sleep(3); a = sum(p.num_ctx_switches())
        print("RESULT ctxsw in 3 s after triggers expired:", a - b)

    def test_child_reaped_when_idle(self):
        self.make_executable_service("rpc", "qubes.Service", "#!/bin/sh\nexit 3\n")
        target, dom0 = self.execute_qubesrpc("qubes.Service", "domX")
        target.send_message(qrexec.MSG_DATA_STDIN, b"")
        target.recv_all_messages()
        dom0.conn.settimeout(2)
        t = time.monotonic(); self.check_dom0(dom0)
        print("RESULT CONNECTION_TERMINATED after %.1f ms" % ((time.monotonic() - t) * 1e3))
