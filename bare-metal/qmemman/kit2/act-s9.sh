# Scenario 9: restart the daemon unit while it is balancing (churn running).
. /root/perf2bm-qm/bin/lib.sh
sleep 30
mark restart_begin "old_pid=$(systemctl show -p MainPID --value "$UNIT")"
systemctl restart "$UNIT"; rc=$?
mark restart_end "rc=$rc new_pid=$(systemctl show -p MainPID --value "$UNIT") active=$(systemctl is-active "$UNIT")"
sleep 45
mark obs_end "qmemmand_processes=$(pgrep -fc 'bin/qmemmand') pids=$(pgrep -f 'bin/qmemmand' | tr '\n' ' ')"
