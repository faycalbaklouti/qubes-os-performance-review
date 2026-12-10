set -u
Q=/root/perf2bm-qm
for i in $(seq 1 90); do grep -q SERIES_EXIT $Q/runs/series-1.log && ! systemctl is-active -q perf2bm-series-1 && break; sleep 2; done
echo "waited_loops=$i"; tail -5 $Q/runs/series-1.log
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman)"
$Q/bin/arm.sh failsafe 40
systemd-run --unit=perf2bm-series-2 --collect $Q/bin/series.sh 2 30 240
sleep 3; systemctl is-active perf2bm-series-2; tail -4 $Q/runs/series-2.log; date -u +%FT%TZ
