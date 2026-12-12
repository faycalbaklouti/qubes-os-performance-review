# s5 (check 2): the request's lines, verbatim except the qube name; extras are marked.
: begin s5; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
C=$(dirname "$T")/__pycache__
: extra, not in the request: module and bytecode state before the overlay, and a copy of the bytecode for an exact restore
stat -c '%n size=%s mode=%a owner=%U:%G mtime=%Y inode=%i links=%h' "$T" "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc
sha256sum "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc
sudo cp -p "$C"/tarwriter.cpython-313.opt-1.pyc ~/tw-live/orig-tarwriter.cpython-313.opt-1.pyc
sudo cp ~/tw-live/tarwriter.py "$T" && sha256sum "$T" ~/tw-live/tarwriter.py    # the two hashes must be equal
echo tw-live-passphrase > ~/tw-live/pass && mkdir -p ~/tw-live/backup
qvm-backup --yes -p ~/tw-live/pass ~/tw-live/backup perf2b2-tw-live-test; echo "backup rc=$?"
qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup/qubes-backup-*; echo "verify rc=$?"
: extra, not in the request: the glob above matched no file in the stock control s4 \(qvm-backup names the file qubes-DATE-TIME\); the same verify on the file qvm-backup created:
ls -la ~/tw-live/backup/
qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup/qubes-*; echo "verify rc=$?"
: extra, not in the request: the installed file is still the patched one at the end, and the bytecode state
sha256sum "$T" ~/tw-live/tarwriter.py
stat -c '%n size=%s mode=%a owner=%U:%G mtime=%Y inode=%i links=%h' "$T" "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc
ls -la ~/tw-live/backup
: end s5; date -u +%FT%T.%3NZ
