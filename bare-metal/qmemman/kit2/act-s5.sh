# Scenario 5: qube starts while balances are being postponed (churn running).
# 10 starts of the 400 MiB PVH qube perf2bm-qm-s, then N_HVM starts of the HVM qube perf2bm-qm-h (stubdomain).
. /root/perf2bm-qm/bin/lib.sh
N_HVM=${1:-4}
sleep 20
for i in $(seq 1 10); do
  mark pvh_start_$i
  r=$(timed timeout 300 qvm-start perf2bm-qm-s)
  mark pvh_started_$i "$r domid=$(xl domid perf2bm-qm-s 2>/dev/null)"
  sleep 3
  r=$(timed timeout 120 qvm-shutdown --wait --timeout 100 perf2bm-qm-s)
  mark pvh_halted_$i "$r"
  sleep 3
done
for i in $(seq 1 "$N_HVM"); do
  mark hvm_start_$i
  r=$(timed timeout 300 qvm-start perf2bm-qm-h)
  mark hvm_started_$i "$r domid=$(xl domid perf2bm-qm-h 2>/dev/null) dm_domid=$(xl domid perf2bm-qm-h-dm 2>/dev/null)"
  sleep 3
  r=$(timed timeout 150 qvm-shutdown --wait --timeout 120 perf2bm-qm-h)
  mark hvm_halted_$i "$r"
  sleep 3
done
