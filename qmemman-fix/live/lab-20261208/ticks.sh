# qmemman-fix: run as root inside the throwaway qube; prints xen-balloon kthread CPU ticks (utime+stime),
# balloon target/current and meminfo-writer ticks
bp=$(pgrep -x xen-balloon | head -1)
mw=$(pgrep -x meminfo-writer | head -1)
X=/sys/devices/system/xen_memory/xen_memory0
echo "balloon_ticks=$(awk '{print $14+$15}' /proc/$bp/stat) meminfo_writer_ticks=$(awk '{print $14+$15}' /proc/$mw/stat) target_kb=$(cat $X/target_kb) current_kb=$(cat $X/info/current_kb) clk_tck=$(getconf CLK_TCK) scrub_pages=$(cat /sys/module/xen_balloon/parameters/scrub_pages 2>/dev/null || cat $X/scrub_pages 2>/dev/null)"
