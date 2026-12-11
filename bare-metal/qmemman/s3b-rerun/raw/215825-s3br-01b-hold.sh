set -u
. /root/perf2bm-s3br/bin/lib.sh
d=$(xl domid perf2bm-qm-g)
echo "before: used=$(( $(xenstore-read /local/domain/$d/memory/meminfo) / 1024 )) MiB target=$(xenstore-read /local/domain/$d/memory/target) hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max)"
qrun perf2bm-qm-g 'systemctl stop perf2bm-hold; systemctl reset-failed perf2bm-hold 2>/dev/null; systemd-run -q --unit=perf2bm-hold python3 /home/user/perf2bm/hold.py 382; sleep 3; echo "hold=$(systemctl is-active perf2bm-hold) $(journalctl -u perf2bm-hold -o cat --no-pager | tail -1)"'
sleep 15
echo "after hold 382 MiB: used=$(( $(xenstore-read /local/domain/$d/memory/meminfo) / 1024 )) MiB"
echo "swap reset: $(qrun perf2bm-qm-g 'bash /home/user/perf2bm/swapreset.sh')"
sleep 5
for k in 1 2 3; do echo "used=$(( $(xenstore-read /local/domain/$d/memory/meminfo) / 1024 )) MiB target=$(xenstore-read /local/domain/$d/memory/target) xl_mem=$(xl list perf2bm-qm-g | awk 'NR==2 {print $3}')"; sleep 5; done
