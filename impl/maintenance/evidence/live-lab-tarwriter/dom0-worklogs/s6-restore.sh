# s6 (restore): the request's restore lines (qube name per lab rule) plus exact-restore extras.
# The request's last line (cd ~ && rm -rf ~/tw-live) runs separately, after the logs are copied out of dom0.
: begin s6; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
C=$(dirname "$T")/__pycache__
sudo cp ~/tw-live/tarwriter.py.stock "$T" && sha256sum -c installed.sha         # expect: OK
: extra, not in the request: original mtime of the module and the original bytecode hard link
sudo touch -m -d @1792195200 "$T"
sha256sum "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc ~/tw-live/orig-tarwriter.cpython-313.opt-1.pyc
if [ "$(sha256sum < "$C"/tarwriter.cpython-313.opt-1.pyc)" = "$(sha256sum < ~/tw-live/orig-tarwriter.cpython-313.opt-1.pyc)" ]; then
  [ "$(stat -c %i "$C"/tarwriter.cpython-313.pyc)" = "$(stat -c %i "$C"/tarwriter.cpython-313.opt-1.pyc)" ] || sudo ln -f "$C"/tarwriter.cpython-313.opt-1.pyc "$C"/tarwriter.cpython-313.pyc
else
  echo "PYC_RESTORE_NEEDS_MANUAL: opt-1.pyc changed"
fi
stat -c '%n size=%s mode=%a owner=%U:%G mtime=%Y inode=%i links=%h' "$T" "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc
sha256sum "$T" "$C"/tarwriter.cpython-313.pyc "$C"/tarwriter.cpython-313.opt-1.pyc
rpm -V qubes-core-dom0 | grep tarwriter; echo "rpm-V-tarwriter grep rc=$? (1: no line, the files match the package)"
: lab rule: shut down and remove the throwaway qube
qvm-shutdown --wait perf2b2-tw-live-test
qvm-remove --force perf2b2-tw-live-test
: extra, read-back
qvm-ls --raw-list | grep -c perf2b2; sudo lvs --noheadings -o lv_name qubes_dom0 | grep -c perf2b2
ls -la /etc/qubes/backup/
ls -A /var/tmp
: end s6; date -u +%FT%T.%3NZ
