set -u
. /root/perf2bm-s3b/bin/lib.sh
echo "== 4.3.53 path: qvm-prefs maxmem on a running qube, then a netvm change (on_property_set_netvm -> create_qdb_entries)"
date -u +%FT%TZ
for n in x n; do
  q=perf2bm-qm-$n
  qvm-create --class AppVM --template fedora-44-xfce --label red $q || exit 1
  qvm-prefs $q memory 400; qvm-prefs $q maxmem 4000; qvm-prefs $q vcpus 2; qvm-prefs $q netvm ''
  qvm-features $q perf2bm-throwaway 1
done
qvm-prefs perf2bm-qm-n provides_network True; echo "perf2bm-qm-n provides_network=$(qvm-prefs perf2bm-qm-n provides_network)"
echo "start n and x: $(timed timeout 300 qvm-start perf2bm-qm-n perf2bm-qm-x)"
d=$(xl domid perf2bm-qm-x)
hm() { echo "maxmem=$(qvm-prefs perf2bm-qm-x maxmem) hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) target=$(xenstore-read /local/domain/$d/memory/target) netvm=$(qvm-prefs perf2bm-qm-x netvm) mono=$(mono)"; }
sleep 10
echo "after start:            $(hm)"
qvm-prefs perf2bm-qm-x maxmem 8000; echo "qvm-prefs maxmem 8000 rc=$?"
sleep 5
echo "5 s after maxmem 8000:  $(hm)"
echo "set netvm: $(timed qvm-prefs perf2bm-qm-x netvm perf2bm-qm-n)"
echo "right after netvm set:  $(hm)"
sleep 5
echo "5 s after netvm set:    $(hm)"
echo "unset netvm: $(timed qvm-prefs perf2bm-qm-x netvm '')"
echo "after netvm unset:      $(hm)"
journalctl -u qubes-qmemman -o short-monotonic --no-pager --since "-3min" | tail -5
qvm-ls --running --raw-list | sort | tr '\n' ' '; echo
date -u +%FT%TZ
