#!/bin/bash
# Undo apply-fixes.sh inside pb-startup-1 (root), check original content
set -eu
python3 - <<'EOF'
import hashlib


def body_hash(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read().split(b'\n', 1)[1]).hexdigest()[:16]


def file_hash(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


p = '/usr/lib/qubes/init/mount-dirs.sh'
s = open(p).read()
assert s.endswith('\nexit 0\n')
open(p, 'w').write(s[:-len('exit 0\n')] +
                   'under_systemd && systemctl daemon-reload || exit 0\n')
assert body_hash(p) == 'f9cd8360081bebab', body_hash(p)

p = '/usr/bin/qubes-session'
s = open(p).read()
added = (
    '# Applications started from dom0 wait for the qrexec fork server socket\n'
    '# (qubes.WaitForSession), so start the server now instead of in the\n'
    '# autostart processing below (its entry has NotShowIn=X-QUBES). It forks\n'
    '# into background once the socket is ready.\n'
    'if [ -x /usr/bin/qrexec-fork-server ]; then\n'
    '    /usr/bin/qrexec-fork-server\n'
    'fi\n\n')
assert s.count(added) == 1
open(p, 'w').write(s.replace(added, ''))
assert body_hash(p) == 'ff6a4e686beb4a9b', body_hash(p)

p = '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop'
s = open(p).read()
assert s.endswith('NotShowIn=X-QUBES;\n')
open(p, 'w').write(s[:-len('NotShowIn=X-QUBES;\n')])
assert file_hash(p) == '8a815a54dcdd9a00', file_hash(p)
print('reverted to the installed 4.3.48 / 4.3.21 content')
EOF
