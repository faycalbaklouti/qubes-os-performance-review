set -u
Q=/root/perf2bm-qm
for i in $(seq 1 150); do grep -q SERIES_EXIT $Q/runs/series-2.log && ! systemctl is-active -q perf2bm-series-2 && break; sleep 2; done
echo "waited_loops=$i"; tail -6 $Q/runs/series-2.log
echo "qubes-qmemman=$(systemctl is-active qubes-qmemman) failsafe: $(systemctl is-active perf2bm-qm-failsafe.timer)"
$Q/bin/collect-guest.sh core
. $Q/bin/lib.sh
for n in s h; do
  q=perf2bm-qm-$n
  qvm-create --class AppVM --template fedora-44-xfce --label red $q || exit 1
  qvm-prefs $q memory 400; qvm-prefs $q maxmem 4000; qvm-prefs $q vcpus 2; qvm-prefs $q netvm ''
  qvm-features $q perf2bm-throwaway 1
done
qvm-prefs perf2bm-qm-h virt_mode hvm
for n in s h; do q=perf2bm-qm-$n; echo "$q memory=$(qvm-prefs $q memory) maxmem=$(qvm-prefs $q maxmem) virt_mode=$(qvm-prefs $q virt_mode) kernel=$(qvm-prefs $q kernel)"; done
echo "warm-up start s: $(timed timeout 300 qvm-start perf2bm-qm-s)"; xl list | grep perf2bm-qm-s
echo "warm-up stop s: $(timed timeout 120 qvm-shutdown --wait --timeout 100 perf2bm-qm-s)"
echo "warm-up start h: $(timed timeout 300 qvm-start perf2bm-qm-h)"; xl list | grep perf2bm-qm-h
echo "warm-up stop h: $(timed timeout 150 qvm-shutdown --wait --timeout 120 perf2bm-qm-h)"
timeout 60 qvm-run -p -u root perf2bm-qm-i1 'cat > /home/user/perf2bm/grow3g.py' < $Q/bin/grow3g.py
timeout 60 qvm-run -p -u root perf2bm-qm-i7 'cat > /home/user/perf2bm/risingwriter.py' < $Q/bin/risingwriter.py
timeout 60 qvm-run -p -u root perf2bm-qm-i2 'mkdir -p /home/user/perf2bm/ffprof && cat > /home/user/perf2bm/load.html' < $Q/bin/load.html
timeout 60 qvm-run -p -u root perf2bm-qm-i2 'cat > /home/user/perf2bm/ffprof/user.js' < $Q/bin/user.js
qrun perf2bm-qm-i2 'chown -R user:user /home/user/perf2bm/ffprof /home/user/perf2bm/load.html; sha256sum /home/user/perf2bm/load.html /home/user/perf2bm/ffprof/user.js'
qrun perf2bm-qm-i1 'sha256sum /home/user/perf2bm/grow3g.py'
qrun perf2bm-qm-i7 'sha256sum /home/user/perf2bm/risingwriter.py; systemctl is-active qubes-meminfo-writer'
echo "== firefox warm-up run (profile creation), 50 s"
timeout 30 qvm-run -p -u user perf2bm-qm-i2 'nohup firefox --no-remote --profile /home/user/perf2bm/ffprof file:///home/user/perf2bm/load.html > /dev/null 2>&1 & echo started' < /dev/null; echo "qvm-run ff rc=$?"
sleep 25
qrun perf2bm-qm-i2 'echo ff_procs=$(pgrep -c -f /home/user/perf2bm/ffprof) user_procs_rss_MiB=$(ps -o rss= -u user | awk "{s+=\$1} END {print int(s/1024)}")'
sleep 25
qrun perf2bm-qm-i2 'echo ff_procs=$(pgrep -c -f /home/user/perf2bm/ffprof) user_procs_rss_MiB=$(ps -o rss= -u user | awk "{s+=\$1} END {print int(s/1024)}")'
DISPLAY=:0 XAUTHORITY=/home/user/.Xauthority xwininfo -root -tree 2>&1 | grep -i 'perf2bm\|firefox' | head -5
qrun perf2bm-qm-i2 'pkill -f /home/user/perf2bm/ffprof; sleep 5; echo ff_left=$(pgrep -c -f /home/user/perf2bm/ffprof)'
echo "== availcmp smoke (stock service)"; python3 $Q/bin/availcmp.py 3 1
qvm-ls --running --raw-list | sort | tr '\n' ' '; echo

echo "== transient unit restart + LogRateLimitIntervalSec smoke test (dummy sleep unit)"
systemd-run --unit=perf2bm-restart-test -p LogRateLimitIntervalSec=0 sleep 600; echo "run rc=$?"
p1=$(systemctl show -p MainPID --value perf2bm-restart-test)
systemctl restart perf2bm-restart-test; echo "restart rc=$? active=$(systemctl is-active perf2bm-restart-test) pid_before=$p1 pid_after=$(systemctl show -p MainPID --value perf2bm-restart-test) ratelimit=$(systemctl show -p LogRateLimitIntervalUSec --value perf2bm-restart-test)"
systemctl stop perf2bm-restart-test; echo "stop rc=$? state=$(systemctl is-active perf2bm-restart-test)"
echo "== preload feature names in 4.3.53"; grep -n 'features.get("preload-dispvm' /usr/lib/python3.13/site-packages/qubes/vm/mix/dvmtemplate.py | head -5
echo "== journald suppression during the core A/B"; journalctl -b -o short-monotonic --no-pager -u systemd-journald | grep -i suppress | tail -5; echo "suppress_lines=$(journalctl -b --no-pager | grep -ci 'Suppressed')"
