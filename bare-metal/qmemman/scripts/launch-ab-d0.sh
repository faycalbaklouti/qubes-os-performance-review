set -u
Q=/root/perf2bm-qm
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 75
systemd-run --unit=perf2bm-phase-a --collect $Q/bin/phaseA.sh
systemd-run --unit=perf2bm-phase-b --collect bash -c 'sleep 10; while systemctl is-active -q perf2bm-phase-a; do sleep 5; done; /root/perf2bm-qm/bin/arm.sh failsafe 50 > /dev/null; exec /root/perf2bm-qm/bin/phaseB.sh'
sleep 4; echo "phase-a=$(systemctl is-active perf2bm-phase-a) phase-b=$(systemctl is-active perf2bm-phase-b)"; tail -4 $Q/runs/phaseA.log; date -u +%FT%TZ
