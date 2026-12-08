#!/bin/bash
# Apply the release4.3 versions of the two agent commits inside pb-startup-1
# (root). Only the shebang line differs from git (Fedora rpm mangles it), so
# file bodies are checked against the committed content.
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
assert body_hash(p) == 'f9cd8360081bebab', 'unexpected original ' + p
s = open(p).read()
old = 'under_systemd && systemctl daemon-reload || exit 0\n'
assert s.endswith(old)
open(p, 'w').write(s[:-len(old)] + 'exit 0\n')
assert body_hash(p) == '2cacfc75a8e629c6', body_hash(p)

p = '/usr/bin/qubes-session'
assert body_hash(p) == 'ff6a4e686beb4a9b', 'unexpected original ' + p
s = open(p).read()
old = '    systemctl --user start qubes-graphical-session.target\nfi\n\n'
new = old + (
    '# Applications started from dom0 wait for the qrexec fork server socket\n'
    '# (qubes.WaitForSession), so start the server now instead of in the\n'
    '# autostart processing below (its entry has NotShowIn=X-QUBES). It forks\n'
    '# into background once the socket is ready.\n'
    'if [ -x /usr/bin/qrexec-fork-server ]; then\n'
    '    /usr/bin/qrexec-fork-server\n'
    'fi\n\n')
assert s.count(old) == 1
open(p, 'w').write(s.replace(old, new))
assert body_hash(p) == 'e12855f233765cfa', body_hash(p)

p = '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop'
assert file_hash(p) == '8a815a54dcdd9a00', 'unexpected original ' + p
open(p, 'a').write('NotShowIn=X-QUBES;\n')
assert file_hash(p) == 'ba54109a3733a129', file_hash(p)
print('applied: content equals release4.3 commits e1d438f (core-agent) '
      'and 2832e78 (gui-agent)')
EOF
