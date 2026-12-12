#!/usr/bin/env python3
"""One timed run of a real template-extraction function from one source tree.

usage: worker.py <arm> <tree> <extract|import|r2a> <rpm> <name> <dir> <rep>
  extract: qvm_template.extract_rpm(name, rpm, dir); dir must be empty
  import:  qvm_template_postprocess.import_root_img(vm, dir); dir is a template
           dir made by extract_rpm; the fake root volume sha256-hashes the stream
  r2a:     rpm2archive alone, with the arguments the tree's extract_rpm() uses,
           output discarded (component split)
Prints one JSON line: wall time, CPU of child processes (rpm2archive, tar,
truncate), CPU of this python process (the hashing consumer), output digest.
"""
import hashlib
import json
import os
import resource
import subprocess
import sys
import tempfile
import time

arm, tree, mode, rpm_path, name, workdir, rep = sys.argv[1:8]
meta = tempfile.mkdtemp()
os.mkdir(os.path.join(meta, 'qubesadmin-4.4.3.dist-info'))
with open(os.path.join(meta, 'qubesadmin-4.4.3.dist-info', 'METADATA'),
          'w', encoding='ascii') as f:
    # importlib.metadata lookup done at import time by qubesadmin.tools
    f.write('Metadata-Version: 2.1\nName: qubesadmin\nVersion: 4.4.3\n')
sys.path[:0] = [tree, meta]

import qubesadmin.tools.qvm_template as qt  # noqa: E402
import qubesadmin.tools.qvm_template_postprocess as qtp  # noqa: E402

assert qt.__file__.startswith(tree + '/'), qt.__file__
assert qtp.__file__.startswith(tree + '/'), qtp.__file__


def file_sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def tree_digest(top):
    """sha256 over (relative path, type, mode, size, content/link target)"""
    h = hashlib.sha256()
    entries = 0
    for dirpath, dirnames, filenames in os.walk(top):
        dirnames.sort()
        for n in sorted(dirnames + filenames):
            p = os.path.join(dirpath, n)
            st = os.lstat(p)
            rel = os.path.relpath(p, top)
            if os.path.islink(p):
                rec = f'L {rel} {os.readlink(p)}'
            elif os.path.isdir(p):
                rec = f'D {rel} {st.st_mode:o}'
            else:
                rec = f'F {rel} {st.st_mode:o} {st.st_size} {file_sha(p)}'
            h.update(rec.encode() + b'\n')
            entries += 1
    return h.hexdigest(), entries


class Volume:
    result = None

    def import_data_with_size(self, stream, size):
        h = hashlib.sha256()
        n = 0
        while chunk := stream.read(1 << 20):
            h.update(chunk)
            n += len(chunk)
        self.result = {'sha256': h.hexdigest(), 'bytes': n, 'size': size}


class VM:
    def __init__(self):
        self.volumes = {'root': Volume()}


rc0 = resource.getrusage(resource.RUSAGE_CHILDREN)
rs0 = resource.getrusage(resource.RUSAGE_SELF)
t0 = time.monotonic()
if mode == 'extract':
    ok = qt.extract_rpm(name, rpm_path, workdir)
elif mode == 'import':
    vm = VM()
    qtp.import_root_img(vm, workdir)
    ok = True
elif mode == 'r2a':
    args = ['rpm2archive', '-n', '-'] if arm == 'patched' else ['rpm2archive', '-']
    with open(rpm_path, 'rb') as pkg, open(os.devnull, 'wb') as null:
        ok = subprocess.run(args, stdin=pkg, stdout=null, check=False).returncode == 0
else:
    raise SystemExit('bad mode')
t1 = time.monotonic()
rc1 = resource.getrusage(resource.RUSAGE_CHILDREN)
rs1 = resource.getrusage(resource.RUSAGE_SELF)
res = {
    'arm': arm, 'mode': mode, 'rep': int(rep), 'ok': bool(ok),
    'wall_s': round(t1 - t0, 3),
    'child_user_s': round(rc1.ru_utime - rc0.ru_utime, 3),
    'child_sys_s': round(rc1.ru_stime - rc0.ru_stime, 3),
    'self_user_s': round(rs1.ru_utime - rs0.ru_utime, 3),
    'self_sys_s': round(rs1.ru_stime - rs0.ru_stime, 3),
    'loadavg_1m_end': os.getloadavg()[0],
    'module_sha256': {
        'qvm_template.py': file_sha(qt.__file__)[:16],
        'qvm_template_postprocess.py': file_sha(qtp.__file__)[:16]},
}
if mode == 'extract':
    res['tree_sha256'], res['tree_entries'] = tree_digest(workdir)
elif mode == 'import':
    res.update(vm.volumes['root'].result)
print(json.dumps(res), flush=True)
