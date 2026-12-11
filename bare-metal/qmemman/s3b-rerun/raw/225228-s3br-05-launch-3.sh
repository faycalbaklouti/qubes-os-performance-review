set -u
Q=/root/perf2bm-s3br
date -u +%FT%TZ
echo "== overlays against the pushed files"
if ! { (cd $Q/overlay && sha256sum -c $Q/patched-files/SHA256SUMS) && (cd $Q/overlay-fix && sha256sum -c $Q/patched-fix-files/SHA256SUMS); }; then
  echo "STOP: the overlays do not match the pushed files; run scripts/push-overlays.sh"; exit 1
fi
cat $Q/overlay-sums.txt
echo "== guests: timers, churn and hold units, used swap"
for q in $(qvm-ls --running --raw-list | grep '^perf2bm-qm-' | sort); do
  echo "$q $(timeout 30 qvm-run -p -u root "$q" 'echo -n "update-check.timer=$(systemctl is-active qubes-update-check.timer) tmpfiles-clean.timer=$(systemctl is-active systemd-tmpfiles-clean.timer) churn=$(systemctl is-active perf2bm-churn) hold=$(systemctl is-active perf2bm-hold) "; grep -E "SwapTotal|SwapFree" /proc/meminfo | tr -s " " | tr "\n" " "' < /dev/null)"
done
echo "== NotifyUpdates lines in the dom0 journal in the last 2 hours: $(journalctl --since -2h --no-pager | grep -c NotifyUpdates)"
echo "spare now (stock service):"; python3 $Q/bin/availcmp.py 3 1
d=$(xl domid perf2bm-qm-g); echo "grower: hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) target=$(xenstore-read /local/domain/$d/memory/target) used=$(xenstore-read /local/domain/$d/memory/meminfo) xl_mem=$(xl list perf2bm-qm-g | awk 'NR==2 {print $3}')"
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 45
systemd-run --unit=perf2bm-s3br-3 --collect --setenv=MODE=start $Q/bin/phaseS3br.sh 3 4 stock patched fix patched fix stock
sleep 3; systemctl is-active perf2bm-s3br-3; tail -3 $Q/runs/phaseS3br-3.log; date -u +%FT%TZ
