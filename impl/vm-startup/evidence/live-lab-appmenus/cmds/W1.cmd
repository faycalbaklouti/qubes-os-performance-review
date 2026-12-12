: perf2b2-appmenus-lab2 W1 window
export SYSTEMD_PAGER=cat PAGER=cat
echo "T0=$(date +%s)" > /tmp/perf2b2-appmenus-lab2/window.env
echo "### window_start_utc=$(date -u +%FT%T.%3NZ) $(cat /tmp/perf2b2-appmenus-lab2/window.env)"
echo "### who (before)"; who
echo "### qvm-ls --running (before)"; qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null 2>&1
runuser -l user -c 'export SYSTEMD_PAGER=cat PAGER=cat; cd /home/user/appmenus-live && sha256sum live-check.sh live-check-perf2b2.sh qubesappmenusext-__init__.py.r1-release4.3 && bash live-check-perf2b2.sh ./qubesappmenusext-__init__.py.r1-release4.3 default-dvm 2>&1 | tee live-check.out; echo "### pipeline rc=${PIPESTATUS[0]}"' < /dev/null
echo "### qvm-ls --running (after)"; qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null 2>&1
echo "### who (after)"; who
echo "T1=$(date +%s)" >> /tmp/perf2b2-appmenus-lab2/window.env
echo "### window_end_utc=$(date -u +%FT%T.%3NZ) $(tr '\n' ' ' < /tmp/perf2b2-appmenus-lab2/window.env)"
