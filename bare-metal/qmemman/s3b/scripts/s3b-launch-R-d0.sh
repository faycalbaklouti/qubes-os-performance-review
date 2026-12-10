set -u
Q=/root/perf2bm-s3b
date -u +%FT%TZ
echo "== guests: update check (OnBootSec=5min), next timers, churn and hold units"
for q in $(qvm-ls --running --raw-list | grep '^perf2bm-qm-' | sort); do
  echo "$q $(timeout 30 qvm-run -p -u root $q 'systemctl show -p ExecMainExitTimestamp -p Result qubes-update-check.service | tr "\n" " "; for t in qubes-update-check systemd-tmpfiles-clean; do echo -n "$t.next=$(systemctl show -p NextElapseUSecRealtime --value $t.timer) "; done; echo -n "churn=$(systemctl is-active perf2bm-churn) hold=$(systemctl is-active perf2bm-hold)"' < /dev/null)"
done
echo "== NotifyUpdates lines in the dom0 journal since 17:50: $(journalctl --since '2026-12-10 17:50:00' --no-pager | grep -c NotifyUpdates)"
echo "spare now (stock service):"; python3 $Q/bin/availcmp.py 3 1
d=$(xl domid perf2bm-qm-g); echo "grower: hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) target=$(xenstore-read /local/domain/$d/memory/target) used=$(xenstore-read /local/domain/$d/memory/meminfo) xl_mem=$(xl list perf2bm-qm-g | awk 'NR==2 {print $3}')"
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 30
systemd-run --unit=perf2bm-s3b-R --collect --setenv=MODE=short $Q/bin/phaseS3b.sh R 4 stock patched stock patched
sleep 3; systemctl is-active perf2bm-s3b-R; tail -3 $Q/runs/phaseS3b-R.log; date -u +%FT%TZ
