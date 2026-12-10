# Scenario 1: idle desktop (churn stopped beforehand), then a browser session in one qube:
# Firefox in perf2bm-qm-i2 on its own profile, showing the local page load.html for 180 s.
. /root/perf2bm-qm/bin/lib.sh
sleep 30
mark idle_begin
sleep 120
mark idle_end
mark browser_begin
timeout 30 qvm-run -p -u user perf2bm-qm-i2 'nohup firefox --no-remote --profile /home/user/perf2bm/ffprof file:///home/user/perf2bm/load.html > /dev/null 2>&1 & echo started' < /dev/null
echo "qvm-run firefox rc=$?"
sleep 180
mark browser_end "$(qrun perf2bm-qm-i2 'echo ff_procs=$(pgrep -c -f /home/user/perf2bm/ffprof) user_procs_rss_MiB=$(ps -o rss= -u user | awk "{s+=\$1} END {print int(s/1024)}")')"
qrun perf2bm-qm-i2 'pkill -f /home/user/perf2bm/ffprof; sleep 5; pgrep -c -f /home/user/perf2bm/ffprof'
mark browser_closed
sleep 20
