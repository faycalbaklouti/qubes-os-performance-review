# Scenario 4: shut a qube (perf2bm-qm-i6) down on a quiet system (churn stopped), 3 times;
# the analysis measures when its memory is handed out after @releaseDomain.
. /root/perf2bm-qm/bin/lib.sh
sleep 5
python3 $Q/bin/availcmp.py 25 0.5 > "$D/availcmp-quiet.txt" 2>&1
for i in 1 2 3; do
  mark shutdown_begin_$i "domid=$(xl domid perf2bm-qm-i6)"
  r=$(timed timeout 120 qvm-shutdown --wait --timeout 100 perf2bm-qm-i6)
  mark halted_$i "$r"
  sleep 25
  mark start_begin_$i
  r=$(timed timeout 300 qvm-start perf2bm-qm-i6)
  mark started_$i "$r domid=$(xl domid perf2bm-qm-i6)"
  QT=60 qrun perf2bm-qm-i6 'systemd-run -q --unit=perf2bm-qsamp python3 /home/user/perf2bm/qsamp.py; systemctl is-active perf2bm-qsamp'
  sleep 30
done
