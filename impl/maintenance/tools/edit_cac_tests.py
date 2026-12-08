#!/usr/bin/python3
"""qubes-core-admin-client: tests for rpm2archive -n (run in the repo root)"""


def sub(path, old, new, count=1):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count(old) == count, (path, old, text.count(old))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new))


T = "qubesadmin/tests/tools/qvm_template.py"
sub(T, "mock.call(['rpm2archive', '-'],", "mock.call(['rpm2archive', '-n', '-'],",
    count=2)
sub(T, """            mock.call([
                    'tar',
                    'xz',
""", """            mock.call([
                    'tar',
                    'x',
""")
sub(T, """                    mock.call([
                            'tar',
                            'xz',
""", """                    mock.call([
                            'tar',
                            'x',
""")
sub(T, """                ]))
                self.assertAllCalled()

    @mock.patch('qubesadmin.tools.qvm_template.get_keys_for_repos')
""", """                ]))
                self.assertAllCalled()

    @mock.patch('os.path.exists')
    @mock.patch('subprocess.Popen')
    def test_012_extract_rpm_uncompressed(self, mock_popen, mock_path_exists):
        # the payload must not be gzipped by rpm2archive only to be
        # decompressed by tar
        mock_popen.return_value.__enter__.return_value = mock_popen.return_value
        mock_popen.return_value.returncode = 0
        mock_path_exists.return_value = False
        with tempfile.NamedTemporaryFile() as fd, \\
                tempfile.TemporaryDirectory() as tmpdir:
            ret = qubesadmin.tools.qvm_template.extract_rpm(
                'test-vm', fd.name, tmpdir)
        self.assertEqual(ret, True)
        rpm2archive_cmd = mock_popen.call_args_list[0].args[0]
        tar_cmd = mock_popen.call_args_list[1].args[0]
        self.assertEqual(rpm2archive_cmd[0], 'rpm2archive')
        self.assertIn('-n', rpm2archive_cmd)
        self.assertEqual(tar_cmd[0], 'tar')
        self.assertNotIn('z', tar_cmd[1])
        self.assertAllCalled()

    @mock.patch('qubesadmin.tools.qvm_template.get_keys_for_repos')
""")

P = "qubesadmin/tests/tools/qvm_template_postprocess.py"
sub(P, """import argparse
import asyncio
import os
import subprocess
import tempfile
import time
""", """import argparse
import asyncio
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
""")
sub(P, """    def test_001_import_root_img_tar(self):
        root_img = os.path.join(self.source_dir.name, 'root.img')
""", """    def _import_root_img_tar(self):
        root_img = os.path.join(self.source_dir.name, 'root.img')
""")
sub(P, """        vm = self.app.domains['test-vm']
        qubesadmin.tools.qvm_template_postprocess.import_root_img(
            vm, self.source_dir.name)
        self.assertAllCalled()

    def test_002_import_root_img_no_overwrite(self):
""", """        vm = self.app.domains['test-vm']
        qubesadmin.tools.qvm_template_postprocess.import_root_img(
            vm, self.source_dir.name)
        self.assertAllCalled()

    def test_001_import_root_img_tar(self):
        self._import_root_img_tar()

    def test_002_import_root_img_no_overwrite(self):
""")

sub(P, """    def test_005_reset_private_img(self):
""", """    def test_003_import_root_img_tar_uncompressed(self):
        # rpm2archive must give tar a plain tar stream; gzip would only be
        # undone by tar right away
        real_rpm2archive = shutil.which('rpm2archive')
        self.assertIsNotNone(real_rpm2archive)
        wrapper_dir = os.path.join(self.source_dir.name, 'wrapper')
        os.mkdir(wrapper_dir)
        stream_path = os.path.join(self.source_dir.name, 'rpm2archive.out')
        wrapper_path = os.path.join(wrapper_dir, 'rpm2archive')
        with open(wrapper_path, 'w', encoding="utf-8") as f_wrapper:
            f_wrapper.write(
                '#!/bin/sh\\n'
                f'"{real_rpm2archive}" "$@" >"{stream_path}" || exit\\n'
                f'exec cat "{stream_path}"\\n')
        os.chmod(wrapper_path, 0o755)
        with mock.patch.dict(os.environ, {
                'PATH': wrapper_dir + os.pathsep + os.environ['PATH']}):
            self._import_root_img_tar()
        with open(stream_path, 'rb') as f_stream:
            self.assertNotEqual(f_stream.read(2), b'\\x1f\\x8b',
                'rpm2archive output is gzip-compressed')
        # mode 'r:' fails on compressed data
        with tarfile.open(stream_path, 'r:') as tar:
            names = tar.getnames()
        self.assertTrue(any(name.endswith('/root.img.part.00')
            for name in names), names)

    def test_005_reset_private_img(self):
""")
