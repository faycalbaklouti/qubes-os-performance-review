set -u
Q=/root/perf2bm-qm
echo "spare now (stock service, grower idle):"; python3 $Q/bin/availcmp.py 3 1
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 25
systemd-run --unit=perf2bm-s3-A2 --collect $Q/bin/phaseS3.sh A2 4 patched stock patched stock
sleep 3; systemctl is-active perf2bm-s3-A2; tail -2 $Q/runs/phaseS3-A2.log; date -u +%FT%TZ
