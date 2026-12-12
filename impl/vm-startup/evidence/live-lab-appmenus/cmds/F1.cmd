: perf2b2-appmenus-lab2 F1 freshness-current
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
echo "-- dom0 features before"; qvm-features dom0 < /dev/null
echo "-- qubes-dom0-update --check-only"; timeout 300 qubes-dom0-update --check-only < /dev/null 2>&1 | tail -n 15; echo "check rc=${PIPESTATUS[0]}"
date -u +%FT%T.%3NZ
