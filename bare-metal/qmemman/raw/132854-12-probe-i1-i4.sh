set -u
echo "== memory-block probe (stock daemon running, churn stopped)"
for q in perf2bm-qm-i1 perf2bm-qm-i4; do
  echo "-- $q target=$(xenstore-read /local/domain/$(xl domid $q)/memory/target) hotplug-max=$(xenstore-read /local/domain/$(xl domid $q)/memory/hotplug-max) static-max=$(xenstore-read /local/domain/$(xl domid $q)/memory/static-max)"
  timeout 60 qvm-run -p -u root $q 'echo "block_size=$(cat /sys/devices/system/memory/block_size_bytes) blocks=$(ls -d /sys/devices/system/memory/memory* | wc -l) online=$(grep -l online /sys/devices/system/memory/memory*/state | wc -l)"; grep -E "^(MemTotal|MemFree|MemAvailable|Cached|Buffers|SwapTotal|SwapFree|Shmem|PageTables):" /proc/meminfo | tr -s " " | tr "\n" " "; echo; echo "min_free_kbytes=$(cat /proc/sys/vm/min_free_kbytes) meminfo-writer: $(systemctl show -p ExecStart --value qubes-meminfo-writer | head -c 200)"' < /dev/null
done
