"""Behavioural harness for qubes-gui-agent-linux appvm-scripts/usrbin/qubes-session
and the qrexec fork server autostart entry.

Runs the real qubes-session script (absolute paths redirected to a sandbox)
with stub commands. The stub fork server behaves like the real binary
(qubes-core-qrexec agent/qrexec-fork-server.c: bind the socket, then fork
into background, parent exits 0) and records the signal dispositions it
inherited and those of a "service" it starts the way do_exec() does.
qubes-session-autostart is replaced by a stub that uses the real
entry_should_be_started() from qubes-core-agent-linux on the real
qubes-qrexec-fork-server.desktop.

Environment: GUI_AGENT_DIR (tree under test), CORE_AGENT_DIR.
"""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest

GUI_AGENT_DIR = os.environ['GUI_AGENT_DIR']
CORE_AGENT_DIR = os.environ['CORE_AGENT_DIR']
SESSION = os.path.join(GUI_AGENT_DIR, 'appvm-scripts/usrbin/qubes-session')
DESKTOP = os.path.join(
    GUI_AGENT_DIR,
    'appvm-scripts/etc/xdgautostart/qubes-qrexec-fork-server.desktop')
SIGINT_SIGQUIT = (1 << (signal.SIGINT - 1)) | (1 << (signal.SIGQUIT - 1))

LOG_STUB = '''#!/bin/sh
echo "${0##*/}${1+ $*}" >> "$TEST_LOG"
'''

QUBESDB_READ_STUB = '''#!/bin/sh
case "$1" in
    /qubes-vm-type) echo AppVM;;
    /qubes-vm-updateable) echo False;;
esac
'''

FUNCTIONS_STUB = '''
qsvc() {
    [ -e "$TEST_DIR/qsvc/$1" ]
}
'''

FORK_SERVER_STUB = '''#!/usr/bin/python3
import os, signal, socket, sys, time

def log(msg):
    with open(os.environ['TEST_LOG'], 'a') as f:
        f.write(msg + '\\n')

def sigign():
    with open('/proc/self/status') as f:
        for line in f:
            if line.startswith('SigIgn:'):
                return line.split()[1]

with open('/proc/%d/comm' % os.getppid()) as f:
    parent = f.read().strip()
# Python changes SIGPIPE/SIGXFSZ at start-up, but keeps an inherited SIG_IGN
# for SIGINT and does not touch SIGQUIT, so those two bits are as inherited.
log('forkserver-start parent=%s sigign=%s' % (parent, sigign()))
time.sleep(float(os.environ.get('TEST_BIND_DELAY', '0')))
path = os.environ['TEST_SOCK']
try:
    os.unlink(path)
except FileNotFoundError:
    pass
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.bind(path)
s.listen(5)
log('forkserver-bound')
if os.fork():
    sys.exit(0)
with open(os.path.join(os.environ['TEST_DIR'], 'daemons'), 'a') as f:
    f.write('%d\\n' % os.getpid())
signal.signal(signal.SIGCHLD, signal.SIG_IGN)
signal.signal(signal.SIGPIPE, signal.SIG_IGN)
if os.fork() == 0:
    # like do_exec(): reset SIGCHLD/SIGPIPE, then exec the service
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    fd = os.open(os.path.join(os.environ['TEST_DIR'], 'service-status'),
                 os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    os.dup2(fd, 1)
    os.execvp('grep', ['grep', '^SigIgn:', '/proc/self/status'])
time.sleep(60)
'''

AUTOSTART_STUB = '''#!/usr/bin/python3
import importlib.machinery, importlib.util, os, subprocess, sys

def log(msg):
    with open(os.environ['TEST_LOG'], 'a') as f:
        f.write(msg + '\\n')

log('autostart-begin socket=%s' % (
    'yes' if os.path.exists(os.environ['TEST_SOCK']) else 'no'))
core = os.environ['CORE_AGENT_DIR']
sys.path.insert(0, core)
loader = importlib.machinery.SourceFileLoader(
    'qubes_session_autostart', os.path.join(core, 'app-menu',
                                            'qubes-session-autostart'))
spec = importlib.util.spec_from_loader(loader.name, loader)
autostart = importlib.util.module_from_spec(spec)
loader.exec_module(autostart)
from xdg.DesktopEntry import DesktopEntry
entry = DesktopEntry(os.environ['TEST_DESKTOP_FILE'])
if autostart.entry_should_be_started(entry, sys.argv[1:]):
    assert entry.getExec() == '/usr/bin/qrexec-fork-server'
    log('autostart-launch')
    try:
        # Gio does not wait for the started program either
        subprocess.Popen([os.environ['TEST_FORK_SERVER']],
                         restore_signals=False)
    except FileNotFoundError:
        log('autostart-launch-failed')
else:
    log('autostart-skip')
'''


class TC_00_QubesSession(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(self.cleanup)
        self.bin = os.path.join(self.dir, 'bin')
        for d in ('bin', 'qsvc', 'none', 'home', 'xdg/systemd'):
            os.makedirs(os.path.join(self.dir, d))
        self.log = os.path.join(self.dir, 'log')
        self.sock = os.path.join(self.dir, 'qrexec-server.user.sock')
        self.fork_server = os.path.join(self.bin, 'qrexec-fork-server')
        stubs = {
            'xsetroot': LOG_STUB,
            'dbus-update-activation-environment': LOG_STUB,
            'systemctl': LOG_STUB,
            'sleep': LOG_STUB,
            'xsession': LOG_STUB,
            'qubesdb-read': QUBESDB_READ_STUB,
            'qubes-session-autostart': AUTOSTART_STUB,
            'qrexec-fork-server': FORK_SERVER_STUB,
        }
        for name, content in stubs.items():
            self.write(os.path.join(self.bin, name), content, 0o755)
        self.write(os.path.join(self.dir, 'functions'), FUNCTIONS_STUB)
        with open(SESSION) as f:
            script = f.read()
        for old, new in (
                ('/usr/lib/qubes/init/functions',
                 os.path.join(self.dir, 'functions')),
                ('/usr/bin/qubesdb-read', os.path.join(self.bin,
                                                       'qubesdb-read')),
                ('/usr/bin/qubes-session-autostart',
                 os.path.join(self.bin, 'qubes-session-autostart')),
                ('/usr/bin/qrexec-fork-server', self.fork_server),
                ('/etc/X11/', os.path.join(self.dir, 'none') + '/')):
            script = script.replace(old, new)
        self.session = os.path.join(self.dir, 'qubes-session')
        self.write(self.session, script, 0o755)

    @staticmethod
    def write(path, content, mode=0o644):
        with open(path, 'w') as f:
            f.write(content)
        os.chmod(path, mode)

    def cleanup(self):
        try:
            with open(os.path.join(self.dir, 'daemons')) as f:
                pids = [int(line) for line in f]
        except FileNotFoundError:
            pids = []
        for pid in pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        shutil.rmtree(self.dir)

    def run_session(self, expected_daemons=1):
        env = {
            'PATH': self.bin + ':/usr/bin:/bin',
            'HOME': os.path.join(self.dir, 'home'),
            'XDG_RUNTIME_DIR': os.path.join(self.dir, 'xdg'),
            'XSESSION': os.path.join(self.bin, 'xsession'),
            'TEST_DIR': self.dir,
            'TEST_LOG': self.log,
            'TEST_SOCK': self.sock,
            'TEST_FORK_SERVER': self.fork_server,
            'TEST_DESKTOP_FILE': DESKTOP,
            'TEST_BIND_DELAY': '0.2',
            'CORE_AGENT_DIR': CORE_AGENT_DIR,
        }
        # Started like xinit does, SIGINT/SIGQUIT at their defaults. Output
        # goes to a file, as ~/.xsession-errors: the fork server keeps it.
        with open(os.path.join(self.dir, 'output'), 'w') as output:
            proc = subprocess.run([self.session], env=env, timeout=30,
                                  stdout=output, stderr=output,
                                  restore_signals=True)
        status = os.path.join(self.dir, 'service-status')
        deadline = time.monotonic() + 10
        while expected_daemons and time.monotonic() < deadline:
            if os.path.exists(status) and os.path.getsize(status):
                break
            time.sleep(0.05)
        with open(self.log) as f:
            self.events = f.read().splitlines()
        return proc.returncode

    def event_index(self, prefix):
        for i, event in enumerate(self.events):
            if event.startswith(prefix):
                return i
        self.fail('no {!r} event in {!r}'.format(prefix, self.events))

    def fork_server_starts(self):
        return [e for e in self.events if e.startswith('forkserver-start')]

    def test_000_syntax(self):
        subprocess.run(['bash', '-n', SESSION], check=True)

    def test_010_single_fork_server_started_by_session(self):
        self.run_session()
        starts = self.fork_server_starts()
        self.assertEqual(len(starts), 1, self.events)
        self.assertIn('parent=qubes-session ', starts[0])
        self.assertIn('autostart-skip', self.events)
        self.assertLess(
            self.event_index(
                'systemctl --user start qubes-graphical-session.target'),
            self.event_index('forkserver-start'))
        self.assertIn('sleep inf', self.events)

    def test_011_socket_ready_before_autostart(self):
        self.run_session()
        self.assertLess(self.event_index('forkserver-bound'),
                        self.event_index('autostart-begin'))
        self.assertIn('autostart-begin socket=yes', self.events)

    def test_020_sigint_sigquit_not_ignored(self):
        self.run_session()
        starts = self.fork_server_starts()
        self.assertTrue(starts, self.events)
        for start in starts:
            sigign = int(start.split('sigign=')[1], 16)
            self.assertEqual(sigign & SIGINT_SIGQUIT, 0, start)
        with open(os.path.join(self.dir, 'service-status')) as f:
            service = f.read().split()
        self.assertEqual(int(service[1], 16) & SIGINT_SIGQUIT, 0, service)

    def test_030_guivm_session_unchanged(self):
        self.write(os.path.join(self.dir, 'qsvc', 'guivm-gui-agent'), '')
        self.assertEqual(self.run_session(expected_daemons=0), 0)
        self.assertEqual(self.events, ['xsession'])

    def test_031_xfce4_session_still_starts_entry(self):
        # xfce4-session (GuiVM) compares OnlyShowIn/NotShowIn with "XFCE"
        # only (xfce4-session/xfsm-global.c)
        import configparser
        parser = configparser.ConfigParser(interpolation=None)
        parser.optionxform = str
        parser.read(DESKTOP)
        entry = parser['Desktop Entry']
        only = [x for x in entry.get('OnlyShowIn', '').split(';') if x]
        not_ = [x for x in entry.get('NotShowIn', '').split(';') if x]
        if only:
            self.assertIn('xfce', [x.lower() for x in only])
        self.assertNotIn('xfce', [x.lower() for x in not_])

    def test_040_without_fork_server_binary(self):
        os.unlink(self.fork_server)
        self.assertEqual(self.run_session(expected_daemons=0), 0)
        self.assertEqual(self.fork_server_starts(), [])
        self.assertIn('autostart-begin socket=no', self.events)
        self.assertIn('sleep inf', self.events)

    @unittest.skipUnless(shutil.which('desktop-file-validate'),
                         'desktop-file-validate not installed')
    def test_050_desktop_file_valid(self):
        subprocess.run(['desktop-file-validate', DESKTOP], check=True)
