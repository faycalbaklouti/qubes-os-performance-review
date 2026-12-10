# Scenario 2: one qube (perf2bm-qm-i1) allocates 3 GiB at about 1 GiB/s, 6 repeats (churn running).
. /root/perf2bm-qm/bin/lib.sh
sleep 20
for i in 1 2 3 4 5 6; do
  mark grow_begin_$i
  out=$(QT=180 qrun perf2bm-qm-i1 'python3 /home/user/perf2bm/grow3g.py; echo "py_rc=$?"; dmesg | grep -ci "out of memory" | sed "s/^/dmesg_oom_lines=/"')
  mark grow_end_$i "$(echo $out)"
  sleep 20
done
