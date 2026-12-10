set -u
Q=/root/perf2bm-s3b
bash $Q/bin/collect-guest.sh s3b
for q in $(qvm-ls --running --raw-list | grep '^perf2bm-qm-' | sort); do
  timeout 60 qvm-run -p -u root "$q" 'date -u +%FT%T.%NZ; systemctl list-timers --all --no-pager; journalctl -u qubes-update-check -u systemd-tmpfiles-clean -o short-iso-precise --no-pager' < /dev/null > $Q/runs/guest-s3b/$q-timers.txt 2>&1
  echo "$q timers lines=$(wc -l < $Q/runs/guest-s3b/$q-timers.txt)"
done
journalctl --since '2026-12-10 17:50:00' -o short-iso-precise --no-pager | grep -E 'qrexec|NotifyUpdates|CROND|Accepted publickey' > $Q/runs/guest-s3b/dom0-qrexec-cron-ssh-since-1750.txt
echo "dom0 qrexec/cron/ssh lines since 17:50: $(wc -l < $Q/runs/guest-s3b/dom0-qrexec-cron-ssh-since-1750.txt), NotifyUpdates: $(grep -c NotifyUpdates $Q/runs/guest-s3b/dom0-qrexec-cron-ssh-since-1750.txt)"
