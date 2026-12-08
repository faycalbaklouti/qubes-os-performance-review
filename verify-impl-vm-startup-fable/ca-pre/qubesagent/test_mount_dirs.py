import os
import shutil
import subprocess
import tempfile
import unittest

TOPDIR = os.path.join(os.path.dirname(__file__), '..')
MOUNT_DIRS = os.path.join(TOPDIR, 'vm-systemd', 'mount-dirs.sh')
FUNCTIONS = os.path.join(TOPDIR, 'init', 'functions')

# Every external command used by mount-dirs.sh is replaced by a stub that
# logs its name and arguments.
STUB = '''#!/bin/sh
echo "${0##*/}${1+ $*}" >> "$TEST_LOG"
'''

QUBESDB_READ_STUB = STUB + '''
case "$1" in
    /qubes-vm-persistence) echo "$TEST_PERSISTENCE";;
    *) exit 1;;
esac
'''

QUBESDB_MULTIREAD_STUB = STUB + '''
printf '%s' "$TEST_PERSIST"
'''

FUNCTIONS_OVERRIDES = '''
under_systemd() {
    [ "$TEST_INIT" = systemd ]
}

initialize_home() {
    echo "initialize_home $*" >> "$TEST_LOG"
}
'''


class TC_00_MountDirs(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmpdir)
        self.bindir = os.path.join(self.tmpdir, 'bin')
        self.initdir = os.path.join(self.tmpdir, 'init')
        self.rundir = os.path.join(self.tmpdir, 'run')
        self.log = os.path.join(self.tmpdir, 'log')
        for path in (self.bindir, self.initdir,
                     os.path.join(self.rundir, 'qubes'),
                     os.path.join(self.rundir, 'qubes-service'),
                     os.path.join(self.tmpdir, 'dev')):
            os.makedirs(path)
        with open(os.path.join(self.tmpdir, 'dev', 'xvdb'), 'w'):
            pass

        stubs = {
            os.path.join(self.bindir, 'mount'): STUB,
            os.path.join(self.bindir, 'systemctl'): STUB,
            os.path.join(self.bindir, 'qubesdb-read'): QUBESDB_READ_STUB,
            os.path.join(self.bindir, 'qubesdb-multiread'):
                QUBESDB_MULTIREAD_STUB,
            os.path.join(self.initdir, 'setup-rwdev.sh'): STUB,
            os.path.join(self.initdir, 'setup-rw.sh'): STUB,
        }
        for path, content in stubs.items():
            with open(path, 'w') as f:
                f.write(content)
            os.chmod(path, 0o755)

        with open(FUNCTIONS) as f:
            functions = f.read()
        functions = functions.replace('/var/run/', self.rundir + '/')
        with open(os.path.join(self.initdir, 'functions'), 'w') as f:
            f.write(functions + FUNCTIONS_OVERRIDES)

        with open(MOUNT_DIRS) as f:
            script = f.read()
        script = script.replace('/usr/lib/qubes/init/', self.initdir + '/')
        script = script.replace('/dev/xvdb', self.tmpdir + '/dev/xvdb')
        self.script = os.path.join(self.tmpdir, 'mount-dirs.sh')
        with open(self.script, 'w') as f:
            f.write(script)

    def run_mount_dirs(self, init='systemd', persistence='rw-only',
                       custom_persist=None):
        env = os.environ.copy()
        env['PATH'] = self.bindir + ':' + env['PATH']
        env['TEST_LOG'] = self.log
        env['TEST_INIT'] = init
        env['TEST_PERSISTENCE'] = persistence
        env['TEST_PERSIST'] = ''
        if custom_persist is not None:
            with open(os.path.join(self.rundir, 'qubes-service',
                                   'custom-persist'), 'w'):
                pass
            env['TEST_PERSIST'] = ''.join(
                '/persist/{} = {}\n'.format(i, path)
                for i, path in enumerate(custom_persist))
        proc = subprocess.run(['bash', self.script], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        with open(self.log) as f:
            return f.read().splitlines()

    def flag_exists(self, name):
        return os.path.exists(os.path.join(self.rundir, 'qubes', name))

    def assertNoSystemctl(self, calls):
        self.assertEqual([c for c in calls if c.split()[0] == 'systemctl'],
                         [])

    def test_000_syntax(self):
        subprocess.run(['bash', '-n', MOUNT_DIRS], check=True)

    def test_010_systemd(self):
        calls = self.run_mount_dirs()
        self.assertNoSystemctl(calls)
        self.assertIn('setup-rwdev.sh', calls)
        self.assertIn('mount /rw', calls)
        self.assertIn('setup-rw.sh', calls)
        self.assertIn('initialize_home /rw/home ifneeded', calls)
        # /home and /usr/local are mounted by home.mount and usr-local.mount
        self.assertEqual([c for c in calls if 'bind' in c], [])
        self.assertFalse(self.flag_exists('disable_persistent_home_dir'))
        self.assertFalse(self.flag_exists('disable_persistent_usrlocal_dir'))

    def test_011_systemd_fully_persistent(self):
        calls = self.run_mount_dirs(persistence='full')
        self.assertNoSystemctl(calls)
        self.assertIn('initialize_home /rw/home ifneeded', calls)
        self.assertFalse(self.flag_exists('disable_persistent_home_dir'))
        self.assertFalse(self.flag_exists('disable_persistent_usrlocal_dir'))

    def test_020_systemd_custom_persist(self):
        calls = self.run_mount_dirs(custom_persist=[])
        self.assertNoSystemctl(calls)
        self.assertIn('initialize_home /home unconditionally', calls)
        self.assertTrue(self.flag_exists('disable_persistent_home_dir'))
        self.assertTrue(self.flag_exists('disable_persistent_usrlocal_dir'))

    def test_021_systemd_custom_persist_home(self):
        calls = self.run_mount_dirs(custom_persist=['/home'])
        self.assertNoSystemctl(calls)
        self.assertIn('initialize_home /rw/home ifneeded', calls)
        self.assertFalse(self.flag_exists('disable_persistent_home_dir'))
        self.assertTrue(self.flag_exists('disable_persistent_usrlocal_dir'))

    def test_030_no_systemd(self):
        calls = self.run_mount_dirs(init='init')
        self.assertNoSystemctl(calls)
        self.assertIn('mount -o noauto,bind,defaults,nosuid,nodev '
                      '/rw/home /home', calls)
        self.assertIn('mount -o noauto,bind,defaults /rw/usrlocal /usr/local',
                      calls)

    def test_031_no_systemd_custom_persist(self):
        calls = self.run_mount_dirs(init='init', custom_persist=[])
        self.assertNoSystemctl(calls)
        self.assertIn('initialize_home /home unconditionally', calls)
        self.assertEqual([c for c in calls if 'bind' in c], [])
        self.assertFalse(self.flag_exists('disable_persistent_home_dir'))
        self.assertFalse(self.flag_exists('disable_persistent_usrlocal_dir'))
