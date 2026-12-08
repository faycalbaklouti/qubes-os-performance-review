# Signal state and SIGTERM behaviour of every process qrexec-agent starts, for
# comparing source trees (vm-idle verification; not part of the upstream
# commits). Prints "STATE" and "SIGTERM" lines. As root, the agent takes the PAM
# path of do_exec(), which adds the PAM wrapper process.
import getpass
import os
import signal
import struct
import time

import psutil

from qrexec.tests.socket import qrexec
from qrexec.tests.socket import util
import qrexec.tests.socket.agent as A

MODE = "root" if os.geteuid() == 0 else "user"
SERVICE = "#!/bin/sh\nread -r line || :\n"


def sig_fields(pid):
    out = {}
    with open("/proc/%d/status" % pid) as f:
        for line in f:
            key = line.split(":")[0]
            if key in ("SigBlk", "SigIgn", "SigCgt"):
                out[key] = int(line.split()[1], 16)
    return out


def report_state(label, proc):
    f = sig_fields(proc.pid)
    print(
        "STATE %s/%s: name=%s SigBlk=%#x SigIgn=%#x SigCgt=%#x"
        % (MODE, label, proc.name(), f["SigBlk"], f["SigIgn"], f["SigCgt"])
    )


def gone(proc):
    try:
        return proc.status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


def report_sigterm(label, proc, timeout=2.0):
    proc.send_signal(signal.SIGTERM)
    end = time.monotonic() + timeout
    while time.monotonic() < end and not gone(proc):
        time.sleep(0.05)
    print("SIGTERM %s/%s: exited=%s" % (MODE, label, gone(proc)))


def wait_sleeping(*procs):
    for proc in procs:
        util.wait_until(
            lambda: gone(proc) or proc.status() == psutil.STATUS_SLEEPING,
            "process to block",
            n_tries=50,
        )
    time.sleep(0.2)


def release_fifo(path):
    try:
        os.close(os.open(path, os.O_WRONLY | os.O_NONBLOCK))
    except OSError:
        pass


class TestChildState(A.TestAgentBase):
    execute_qubesrpc = A.TestAgentExecQubesRpc.execute_qubesrpc

    def send_exec(self, dom0, msg_type, cmd):
        user = getpass.getuser()
        dom0.send_message(
            msg_type,
            struct.pack("<LL", self.target_domain, self.target_port)
            + ("%s:%s\0" % (user, cmd)).encode("ascii"),
        )

    # MSG_EXEC_CMDLINE: data process -> [PAM wrapper ->] service, logger
    def exec_cmdline(self):
        self.make_executable_service("rpc", "qubes.Service", SERVICE)
        target, dom0 = self.execute_qubesrpc("qubes.Service", "domX")
        agent = psutil.Process(self.agent.pid)
        util.wait_until(lambda: agent.children(), "data process", n_tries=50)
        [data] = agent.children()
        procs = {}

        def started():
            names = {}
            for p in data.children(recursive=True):
                try:
                    names.setdefault(p.name(), p)
                except psutil.NoSuchProcess:
                    pass
            if "qubes.Service" not in names or "logger" not in names:
                return False
            procs["service"] = names["qubes.Service"]
            procs["logger"] = names["logger"]
            if MODE == "root":
                procs["pam-wrapper"] = names["qubes.Service"].parent()
            return True

        util.wait_until(started, "service and logger", n_tries=50)
        procs["data(in ppoll)"] = data
        wait_sleeping(*procs.values())
        return target, dom0, procs

    def finish(self, target, dom0):
        try:
            target.send_message(qrexec.MSG_DATA_STDIN, b"")
        except (BrokenPipeError, ConnectionResetError):
            pass  # the service is already gone
        target.recv_all_messages()
        self.check_dom0(dom0)

    def test_state_exec_cmdline(self):
        target, dom0, procs = self.exec_cmdline()
        if MODE == "root":
            assert procs["pam-wrapper"].name() == "qrexec-agent"
        for label in sorted(procs):
            report_state("exec_cmdline/" + label, procs[label])
        self.finish(target, dom0)

    def _sigterm_exec_cmdline(self, label):
        target, dom0, procs = self.exec_cmdline()
        report_sigterm("exec_cmdline/" + label, procs[label])
        self.finish(target, dom0)

    def test_sigterm_exec_cmdline_service(self):
        self._sigterm_exec_cmdline("service")

    def test_sigterm_exec_cmdline_logger(self):
        self._sigterm_exec_cmdline("logger")

    def test_sigterm_exec_cmdline_data(self):
        self._sigterm_exec_cmdline("data(in ppoll)")

    def test_sigterm_exec_cmdline_pam_wrapper(self):
        if MODE != "root":
            self.skipTest("PAM wrapper only exists when the agent runs as root")
        self._sigterm_exec_cmdline("pam-wrapper")

    # data process while it waits for the data vchan (poll(), real mask)
    def connecting(self):
        self.make_executable_service("rpc", "qubes.Service", SERVICE)
        self.start_agent()
        dom0 = self.connect_dom0()
        self.send_exec(dom0, qrexec.MSG_EXEC_CMDLINE, "QUBESRPC qubes.Service domX")
        agent = psutil.Process(self.agent.pid)
        util.wait_until(lambda: agent.children(), "data process", n_tries=50)
        [data] = agent.children()
        wait_sleeping(data)
        return dom0, data

    def test_state_connecting(self):
        dom0, data = self.connecting()
        report_state("connecting/data", data)
        target = self.connect_target()
        self.finish(target, dom0)

    def test_sigterm_connecting(self):
        dom0, data = self.connecting()
        report_sigterm("connecting/data", data)
        if not gone(data):
            target = self.connect_target()
            self.finish(target, dom0)

    # MSG_JUST_EXEC: just-exec process -> logger, then it becomes the service
    # (as root: it becomes the PAM wrapper, which starts the service)
    def just_exec(self):
        pidfile = os.path.join(self.tempdir, "service.pid")
        fifo = os.path.join(self.tempdir, "service.fifo")
        os.mkfifo(fifo)
        self.make_executable_service(
            "rpc",
            "qubes.Service",
            "#!/bin/sh\necho $$ > %s\nread -r x < %s || :\n" % (pidfile, fifo),
        )
        self.start_agent()
        dom0 = self.connect_dom0()
        self.send_exec(dom0, qrexec.MSG_JUST_EXEC, "QUBESRPC qubes.Service domX")
        target = self.connect_target()
        target.recv_all_messages()
        self.check_dom0(dom0)
        util.wait_until(lambda: os.path.exists(pidfile), "pidfile", n_tries=50)
        time.sleep(0.2)
        with open(pidfile) as f:
            service = psutil.Process(int(f.read()))
        procs = {"service": service}
        parent = service.parent()
        candidates = service.children()
        if MODE == "root":
            assert parent.name() == "qrexec-agent"
            procs["pam-wrapper"] = parent
            candidates += parent.children()
        [procs["logger"]] = [p for p in candidates if p.name() == "logger"]
        wait_sleeping(*procs.values())
        return procs, fifo

    def test_state_just_exec(self):
        procs, fifo = self.just_exec()
        for label in sorted(procs):
            report_state("just_exec/" + label, procs[label])
        release_fifo(fifo)

    def _sigterm_just_exec(self, label):
        procs, fifo = self.just_exec()
        report_sigterm("just_exec/" + label, procs[label])
        release_fifo(fifo)
        util.wait_until(
            lambda: all(gone(p) for p in procs.values()),
            "service processes to exit",
            n_tries=50,
        )

    def test_sigterm_just_exec_service(self):
        self._sigterm_just_exec("service")

    def test_sigterm_just_exec_logger(self):
        self._sigterm_just_exec("logger")

    def test_sigterm_just_exec_pam_wrapper(self):
        if MODE != "root":
            self.skipTest("PAM wrapper only exists when the agent runs as root")
        self._sigterm_just_exec("pam-wrapper")

    # wait-for-session child, forked by the main loop itself
    def wait_for_session(self):
        pidfile = os.path.join(self.tempdir, "wfs.pid")
        fifo = os.path.join(self.tempdir, "wfs.fifo")
        os.mkfifo(fifo)
        self.make_executable_service(
            "rpc",
            "qubes.WaitForSession",
            "#!/bin/sh\nread user\necho $$ > %s\nread -r x < %s || :\n"
            % (pidfile, fifo),
        )
        self.make_executable_service("rpc", "qubes.Service", SERVICE)
        with open(
            os.path.join(self.tempdir, "rpc-config", "qubes.Service"), "w"
        ) as f:
            f.write("force-user = '%s'\nwait-for-session = 1\n" % getpass.getuser())
        self.start_agent()
        dom0 = self.connect_dom0()
        self.send_exec(dom0, qrexec.MSG_EXEC_CMDLINE, "QUBESRPC qubes.Service domX")
        util.wait_until(lambda: os.path.exists(pidfile), "pidfile", n_tries=50)
        time.sleep(0.2)
        with open(pidfile) as f:
            wfs = psutil.Process(int(f.read()))
        assert wfs.ppid() == self.agent.pid
        wait_sleeping(wfs)
        return dom0, wfs, fifo

    def test_state_wait_for_session(self):
        dom0, wfs, fifo = self.wait_for_session()
        report_state("wait_for_session/child", wfs)
        release_fifo(fifo)
        target = self.connect_target()
        self.finish(target, dom0)

    def test_sigterm_wait_for_session(self):
        dom0, wfs, fifo = self.wait_for_session()
        report_sigterm("wait_for_session/child", wfs)
        release_fifo(fifo)
        target = self.connect_target()
        self.finish(target, dom0)
