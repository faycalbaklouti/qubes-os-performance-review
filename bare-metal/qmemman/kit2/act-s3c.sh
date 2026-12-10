# Scenario 3, level C (spare memory near zero at rest): the grower perf2bm-qm-g allocates 1 GiB at 1 GiB/s and
# holds it 5 s (grow.py), K times, with 20 s between repeats. Usage: act-s3c.sh K
. /root/perf2bm-qm/bin/lib.sh
K=${1:-4}
sleep 20
for i in $(seq 1 "$K"); do
  mark grow_begin_$i
  out=$(QT=180 qrun perf2bm-qm-g 'python3 /home/user/perf2bm/grow.py 1024 1024; echo "py_rc=$?"; dmesg | grep -ci "out of memory" | sed "s/^/dmesg_oom_lines=/"')
  mark grow_end_$i "$(echo $out)"
  sleep 20
done
