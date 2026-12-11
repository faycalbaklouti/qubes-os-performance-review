set -u
Q=/root/perf2bm-s3br
bash $Q/bin/collect-guest.sh s3br
for q in $(qvm-ls --running --raw-list | grep '^perf2bm-qm-' | sort); do
  timeout 60 qvm-run -p -u root "$q" 'date -u +%FT%T.%NZ; systemctl list-timers --all --no-pager; journalctl -u qubes-update-check -u systemd-tmpfiles-clean -o short-iso-precise --no-pager' < /dev/null > $Q/runs/guest-s3br/$q-timers.txt 2>&1
  echo "$q timers lines=$(wc -l < $Q/runs/guest-s3br/$q-timers.txt)"
done
journalctl --since -4h -o short-iso-precise --no-pager | grep -E 'qrexec|NotifyUpdates|CROND|Accepted publickey' > $Q/runs/guest-s3br/dom0-qrexec-cron-ssh-last-4h.txt
echo "dom0 qrexec/cron/ssh lines in the last 4 hours: $(wc -l < $Q/runs/guest-s3br/dom0-qrexec-cron-ssh-last-4h.txt), NotifyUpdates: $(grep -c NotifyUpdates $Q/runs/guest-s3br/dom0-qrexec-cron-ssh-last-4h.txt)"
