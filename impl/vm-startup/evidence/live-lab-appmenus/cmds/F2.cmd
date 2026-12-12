: perf2b2-appmenus-lab2 F2 freshness-security-testing
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
echo "-- qubes-dom0-update --check-only --enablerepo=qubes-dom0-security-testing"; timeout 300 qubes-dom0-update --check-only --enablerepo=qubes-dom0-security-testing < /dev/null 2>&1 | tail -n 15; echo "check rc=${PIPESTATUS[0]}"
echo "-- dom0 features after"; qvm-features dom0 < /dev/null
echo "-- repo files enabled flags"; command grep --color=never -H -E '^\[|^enabled' /etc/yum.repos.d/qubes-dom0.repo | head -n 40
qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null
date -u +%FT%T.%3NZ
