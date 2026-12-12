# s4x (control, NOT requested): verify-only restore of the stock-control backup on the file qvm-backup created.
# In s4 the request's glob qubes-backup-* matched no file: this qvm-backup names the file qubes-<date>T<time>.
: begin s4x; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
ls -la ~/tw-live/backup-stock/
qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup-stock/qubes-*; echo "verify rc=$?"
sha256sum -c installed.sha
: end s4x; date -u +%FT%T.%3NZ
