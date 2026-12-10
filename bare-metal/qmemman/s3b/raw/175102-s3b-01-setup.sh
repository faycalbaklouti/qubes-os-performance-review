#!/bin/bash
# perf2bm scenario 3b (dom0): the overlay as in the main lane, 10 throwaway qubes as in scenario 2 (the grower g, with
# maxmem 8000, in place of i1; churn qubes c1-c3; idle qubes i2-i7), guest scripts and samplers, churn load, the
# grower's base use near 800 MiB (the model's 700 MiB of headroom under a 1500 MiB cap), then hotplug-max capped.
set -u
Q=/root/perf2bm-s3b; SP=/usr/lib/python3.13/site-packages
. $Q/bin/lib.sh
if [ -e $Q/overlay ]; then echo "overlay exists already"; exit 1; fi
mkdir -p $Q/overlay $Q/runs
cp -a $SP/qubes $Q/overlay/
find $Q/overlay/qubes -name __pycache__ -type d -prune -exec rm -rf {} +
for f in qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py; do cp -f $Q/patched-files/$f $Q/overlay/$f; done
echo "== overlay sha256"; (cd $Q/overlay && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py)
echo "== diff -rq installed vs overlay (only the 3 patched files expected)"; diff -rq -x __pycache__ $SP/qubes $Q/overlay/qubes
echo "== installed files"; sha256sum $SP/qubes/qmemman/systemstate.py $SP/qubes/qmemman/algo.py $SP/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf
PYTHONPATH=$Q/overlay python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, s.MIN_SURPLUS_BALANCE_INTERVAL_S, s.MAX_GROWTH_WITHOUT_BALANCE >> 20)'
python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, hasattr(s, "MIN_SURPLUS_BALANCE_INTERVAL_S"))'
sed 's/^log-level = 30$/log-level = 20/' /etc/qubes/qmemman.conf > $Q/qmemman-info.conf
diff /etc/qubes/qmemman.conf $Q/qmemman-info.conf; sha256sum $Q/qmemman-info.conf
QS="g c1 c2 c3 i2 i3 i4 i5 i6 i7"
for n in $QS; do
  q=perf2bm-qm-$n
  qvm-create --class AppVM --template fedora-44-xfce --label red $q || exit 1
  qvm-prefs $q memory 400; qvm-prefs $q maxmem 4000; qvm-prefs $q vcpus 2; qvm-prefs $q netvm ''
  qvm-features $q perf2bm-throwaway 1
done
qvm-prefs perf2bm-qm-g maxmem 8000
for n in $QS; do q=perf2bm-qm-$n; echo "$q memory=$(qvm-prefs $q memory) maxmem=$(qvm-prefs $q maxmem) vcpus=$(qvm-prefs $q vcpus) virt_mode=$(qvm-prefs $q virt_mode) netvm=$(qvm-prefs $q netvm) kernel=$(qvm-prefs $q kernel)"; done
echo "qvm-start: $(timed qvm-start $(for n in $QS; do echo perf2bm-qm-$n; done)) at $(date -u +%FT%TZ)"
for n in $QS; do
  q=perf2bm-qm-$n
  qrun $q 'mkdir -p /home/user/perf2bm'
  for f in qsamp.py churn.py hold.py grow3gw.py; do timeout 60 qvm-run -p -u root $q "cat > /home/user/perf2bm/$f" < $Q/bin/$f; done
  qrun $q 'cd /home/user/perf2bm && sha256sum qsamp.py churn.py hold.py grow3gw.py | cut -c1-12 | tr "\n" " "; systemd-run -q --unit=perf2bm-qsamp python3 /home/user/perf2bm/qsamp.py; echo qsamp=$(systemctl is-active perf2bm-qsamp)' | sed "s/^/$q /"
done
churn_start
d=$(xl domid perf2bm-qm-g)
echo "== grower xenstore memory keys (with permissions)"; xenstore-ls -p /local/domain/$d/memory
echo "== grower kernel and guest view"
qrun perf2bm-qm-g 'uname -r; cat /proc/cmdline; grep -E "MemTotal|MemAvailable|SwapTotal" /proc/meminfo; swapon --show --noheadings; for f in /sys/devices/system/xen_memory/xen_memory0/target_kb /sys/devices/system/xen_memory/xen_memory0/info/*; do echo "$f $(cat $f)"; done; echo "memory blocks: $(ls -d /sys/devices/system/memory/memory* | wc -l) block_size=$(cat /sys/devices/system/memory/block_size_bytes) auto_online=$(cat /sys/devices/system/memory/auto_online_blocks 2>&1)"; echo "guest files naming hotplug-max: $(grep -rl hotplug-max /usr/lib/qubes /usr/bin /usr/sbin /usr/lib/systemd /etc/qubes* 2>/dev/null | tr "\n" " ")"; systemctl is-active qubes-meminfo-writer; systemctl cat qubes-update-check.timer 2>/dev/null | grep -E "^On|^Random"; systemctl list-timers --all --no-pager | head -20'
sleep 20
u=$(xenstore-read /local/domain/$d/memory/meminfo); h=$(( 800 - u / 1024 )); [ $h -lt 0 ] && h=0
echo "== grower base use: idle used $((u / 1024)) MiB, holding $h MiB more"
qrun perf2bm-qm-g "systemd-run -q --unit=perf2bm-hold python3 /home/user/perf2bm/hold.py $h; sleep 3; echo hold=\$(systemctl is-active perf2bm-hold)"
sleep 15
echo "grower used now: $(( $(xenstore-read /local/domain/$d/memory/meminfo) / 1024 )) MiB"
echo "== cap: hotplug-max before $(xenstore-read /local/domain/$d/memory/hotplug-max) KiB (maxmem 8000 gives 8192000)"
echo "target=$(xenstore-read /local/domain/$d/memory/target) static-max=$(xenstore-read /local/domain/$d/memory/static-max) xl_mem=$(xl list perf2bm-qm-g | awk 'NR==2 {print $3}')"
xenstore-write /local/domain/$d/memory/hotplug-max 1536000; echo "write rc=$?"
sleep 10
echo "after cap: hotplug-max=$(xenstore-read /local/domain/$d/memory/hotplug-max) target=$(xenstore-read /local/domain/$d/memory/target) static-max=$(xenstore-read /local/domain/$d/memory/static-max) xl_mem=$(xl list perf2bm-qm-g | awk 'NR==2 {print $3}') qvm-prefs maxmem=$(qvm-prefs perf2bm-qm-g maxmem)"
xenstore-ls -p /local/domain/$d/memory | grep hotplug
qvm-ls --running --raw-list | sort | tr '\n' ' '; echo
xl list; xl info | grep -E 'total_memory|free_memory'
echo "== spare memory (stock service)"; python3 $Q/bin/availcmp.py 3 1
date -u +%FT%TZ
