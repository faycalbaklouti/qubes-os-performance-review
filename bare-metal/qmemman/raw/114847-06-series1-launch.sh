
set -u
Q=/root/perf2bm-qm
echo "== xenstore memory keys of qube domid 2"; xenstore-ls -f /local/domain/2/memory; qvm-features perf2bm-qm-c1 | head -3; qvm-prefs perf2bm-qm-c1 maxmem
$Q/bin/arm.sh failsafe 45
systemd-run --unit=perf2bm-series-1 --collect $Q/bin/series.sh 1 30 240
sleep 3; systemctl is-active perf2bm-series-1; cat $Q/runs/series-1.log; date -u +%FT%TZ
