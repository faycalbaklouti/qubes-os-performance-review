# s4 (control, NOT requested): check 2's backup and verify-only restore with the installed STOCK tarwriter:
# the request's check-2 commands without the install line, into backup-stock/.
: begin s4; date -u +%FT%T.%3NZ
cd ~/tw-live && . ./state.env
sha256sum -c installed.sha
echo tw-live-passphrase > ~/tw-live/pass && mkdir -p ~/tw-live/backup-stock
qvm-backup --yes -p ~/tw-live/pass ~/tw-live/backup-stock perf2b2-tw-live-test; echo "backup rc=$?"
qvm-backup-restore --verify-only -p ~/tw-live/pass ~/tw-live/backup-stock/qubes-backup-*; echo "verify rc=$?"
ls -la ~/tw-live/backup-stock
sha256sum -c installed.sha
: end s4; date -u +%FT%T.%3NZ
