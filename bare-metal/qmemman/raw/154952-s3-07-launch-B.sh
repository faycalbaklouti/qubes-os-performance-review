set -u
Q=/root/perf2bm-qm
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 25
systemd-run --unit=perf2bm-s3-B --collect $Q/bin/phaseS3.sh B 4 stock patched stock patched
sleep 3; systemctl is-active perf2bm-s3-B; tail -3 $Q/runs/phaseS3-B.log; date -u +%FT%TZ
