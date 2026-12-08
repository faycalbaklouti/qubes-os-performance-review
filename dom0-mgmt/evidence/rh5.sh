#!/bin/bash
# pb-dom0mgmt: 300 s real-hardware observation of this qube's memory target churn + xen-balloon CPU
cd /tmp/opencode/pb-dom0mgmt
BP=$(pgrep -x xen-balloon | head -1)
a=$(awk '{print $14+$15}' /proc/$BP/stat); t0=$(date +%s.%N)
timeout 300 xenstore-watch memory 2>/dev/null | while read -r p; do printf '%s %s %s\n' "$(date +%s.%N | cut -c1-14)" "$p" "$(xenstore-read "$p" 2>/dev/null)"; done > rh-5min.txt
b=$(awk '{print $14+$15}' /proc/$BP/stat); t1=$(date +%s.%N)
python3 -c "print(\"balloon_ticks=%d secs=%.1f\" % ($b-$a, $t1-$t0))" > rh-5min.summary
awk '$2=="memory/target"{ if (p!="") { d=$3-p; G+=(d<0?-d:d); n++ } else f=$3; p=$3 } END { printf "target_writes=%d gross_MiB=%.0f net_MiB=%.0f\n", n+1, G/1024, (p-f)/1024 }' rh-5min.txt >> rh-5min.summary
awk '$2=="memory/meminfo"{n++} END {print "meminfo_writes=" n}' rh-5min.txt >> rh-5min.summary
cat /sys/devices/system/xen_memory/xen_memory0/target_kb /sys/devices/system/xen_memory/xen_memory0/info/current_kb >> rh-5min.summary
