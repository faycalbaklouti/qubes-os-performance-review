#!/bin/bash
# perf2bm scenario 3b rerun (in the grower qube, as root): empty the swap. Every active swap device is turned off and
# on again with its priority; `swapon -a` would only re-enable fstab entries, and the zram swap comes from
# zram-generator. Prints one line of key=value pairs: used swap before and after (kB), the devices with their
# priorities before and after, the time taken and an exit status (0 = every swapoff and swapon succeeded).
set -u
used() { awk '/^SwapTotal:/ {t = $2} /^SwapFree:/ {f = $2} END {print t - f}' ./s3b-rerun/dryrun/act-mock/meminfo; }
devices() { awk 'NR > 1 {printf "%s:%s,", $1, $5}' ./s3b-rerun/dryrun/act-mock/swaps; }
t0=$(date +%s.%N)
before=$(used)
devices_before=$(devices)
mapfile -t list < <(awk 'NR > 1 {print $1 " " $5}' ./s3b-rerun/dryrun/act-mock/swaps)
rc=0
for entry in "${list[@]}"; do
  dev=${entry% *}
  prio=${entry##* }
  swapoff "$dev" || rc=1
  if [ "$prio" -ge 0 ]; then swapon -p "$prio" "$dev" || rc=1; else swapon "$dev" || rc=1; fi
done
t1=$(date +%s.%N)
echo "swap_used_before_kB=$before swap_used_after_kB=$(used) devices_before=$devices_before devices_after=$(devices) reset_s=$(awk -v a="$t0" -v b="$t1" 'BEGIN {printf "%.3f", b - a}') reset_rc=$rc"
