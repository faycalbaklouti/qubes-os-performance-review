set -u
Q=/root/perf2bm-qm
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman) churn: $(for n in c1 c2 c3; do timeout 30 qvm-run -p -u root perf2bm-qm-$n 'systemctl is-active perf2bm-churn' < /dev/null; done | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 30
systemd-run --unit=perf2bm-phase-c --collect $Q/bin/phaseC.sh
sleep 2; systemctl is-active perf2bm-phase-c; date -u +%FT%TZ
