# Scenario 7: preloaded disposables (preload-dispvm-max 2 on default-dvm): preload, use one, refill,
# and compare the qmemman-avail-mem file with a recomputation (availcmp.py) while they run.
. /root/perf2bm-qm/bin/lib.sh
count() { qvm-features default-dvm preload-dispvm 2>/dev/null | wc -w; }
wait_count() {
  local want=$1 t
  for t in $(seq 1 180); do [ "$(count)" -eq "$want" ] && break; sleep 1; done
  echo "t=$t n=$(count) list=$(qvm-features default-dvm preload-dispvm 2>/dev/null)"
}
sleep 20
python3 $Q/bin/availcmp.py 30 0.5 > "$D/availcmp-0-before.txt" 2>&1
mark preload_set
qvm-features default-dvm preload-dispvm-max 2
mark preload_full "$(wait_count 2)"
python3 $Q/bin/availcmp.py 40 0.5 > "$D/availcmp-1-full.txt" 2>&1
mark use_begin
r=$(timed timeout 120 qvm-run -p --dispvm=default-dvm 'echo used-$(hostname)')
mark use_end "$r"
mark refill_wait_begin
mark refill_done "$(wait_count 2)"
python3 $Q/bin/availcmp.py 40 0.5 > "$D/availcmp-2-refilled.txt" 2>&1
mark unset_begin
qvm-features --unset default-dvm preload-dispvm-max
mark unset_done "$(wait_count 0)"
sleep 15
mark gone "running_disp=$(qvm-ls --running --raw-list | grep -c '^disp')"
