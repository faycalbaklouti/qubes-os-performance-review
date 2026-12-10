set -u
Q=/root/perf2bm-qm
timeout 60 qvm-run -p -u root perf2bm-qm-g 'cat > /home/user/perf2bm/grow.py' < $Q/bin/grow.py
echo "grow.py in grower: $(timeout 60 qvm-run -p -u root perf2bm-qm-g 'sha256sum /home/user/perf2bm/grow.py' < /dev/null | cut -c1-16) dom0: $(sha256sum $Q/bin/grow.py | cut -c1-16)"
echo "spare now (stock service, grower idle):"; python3 $Q/bin/availcmp.py 3 1
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman); running: $(qvm-ls --running --raw-list | sort | tr '\n' ' ')"
$Q/bin/arm.sh failsafe 25
systemd-run --unit=perf2bm-s3-C --collect --setenv=ACT=act-s3c.sh $Q/bin/phaseS3.sh C 4 stock patched stock patched
sleep 3; systemctl is-active perf2bm-s3-C; tail -2 $Q/runs/phaseS3-C.log; date -u +%FT%TZ
