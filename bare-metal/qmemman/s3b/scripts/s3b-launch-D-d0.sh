set -u
Q=/root/perf2bm-s3b
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 10
systemd-run --unit=perf2bm-s3b-D --collect --setenv=MODE=start $Q/bin/phaseS3b.sh D 1 stock
sleep 3; systemctl is-active perf2bm-s3b-D; tail -3 $Q/runs/phaseS3b-D.log; date -u +%FT%TZ
