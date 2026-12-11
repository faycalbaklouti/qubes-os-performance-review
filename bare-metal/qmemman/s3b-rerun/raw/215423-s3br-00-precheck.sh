
date -u +%FT%TZ; uptime
echo "== qvm-ls"; qvm-ls 2>&1 | grep -v 'please wait'
echo "== running"; qvm-ls --running --raw-list | sort | tr '\n' ' '; echo; xl list
echo "== versions"; rpm -q qubes-core-dom0 qubes-core-dom0-linux xen xen-hypervisor python3-xen qubes-gui-daemon qubes-utils kernel 2>&1 | tr '\n' ' '; echo
uname -r; xl info | grep -E 'xen_version|xen_extra|cc_compile_date|total_memory|free_memory|nr_cpus'
echo "== qmemman"; systemctl is-active qubes-qmemman; p=$(systemctl show -p MainPID --value qubes-qmemman); echo "pid=$p cmd=$(tr '\0' ' ' < /proc/$p/cmdline) PYTHONPATH_entries=$(tr '\0' '\n' < /proc/$p/environ | grep -c '^PYTHONPATH=')"
sha256sum /usr/lib/python3.13/site-packages/qubes/qmemman/systemstate.py /usr/lib/python3.13/site-packages/qubes/qmemman/algo.py /usr/lib/python3.13/site-packages/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf /usr/lib/systemd/system/qubes-qmemman.service
rpm -V qubes-core-dom0; echo "rpm -V rc=$?"
echo "== rerun work dir"; ls -d /root/perf2bm-s3br 2>&1
echo "== leftovers"; systemctl list-units --all --no-legend --plain 'perf2bm*' | head; echo "units=$(systemctl list-units --all --no-legend --plain 'perf2bm*' | wc -l) timers=$(systemctl list-timers --all --no-legend 'perf2bm*' | wc -l)"
ls /root; ls -d /tmp/perf2bm* 2>&1 | head; echo "perf2bm LVs: $(lvs --noheadings -o lv_name qubes_dom0 | grep -c perf2bm)"
echo "== features"; qvm-features dom0 | wc -l; qvm-features default-dvm
echo "== template update service"; systemctl is-active perf2bm-tplupdate; tail -2 /root/perf2bm/tplupdate.out 2>&1
echo "== who reads/writes hotplug-max in dom0 qubes code"; grep -rn "hotplug-max" /usr/lib/python3.13/site-packages/qubes/ --include=*.py | grep -v /tests/
echo "== net.py netvm handler"; grep -n "def on_property_set_netvm" -A 30 /usr/lib/python3.13/site-packages/qubes/vm/mix/net.py | head -45
echo "== kernel taint (expected: O and E from the blkback lane's modules; no reboot)"
tv=$(cat /proc/sys/kernel/tainted); echo "tainted=$tv"
for b in $(seq 0 19); do [ $(( (tv >> b) & 1 )) = 1 ] && echo "  bit $b set ($(( 1 << b )))"; done
echo "uptime since: $(uptime -s)"
echo "xen_blkback: $(grep '^xen_blkback ' /proc/modules) module_taint='$(cat /sys/module/xen_blkback/taint 2>&1)' signer=$(modinfo -F signer xen_blkback 2>&1)"
sha256sum "$(modinfo -n xen_blkback)"; rpm -qf "$(modinfo -n xen_blkback)"
journalctl -k --no-pager | grep -iE "taint|module verification" | tail -3
echo "== freshness"; timeout 400 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True --refresh -q check-upgrade > /root/perf2bm-fresh.txt 2>&1; echo "check-upgrade rc=$? (0 = nothing newer, 100 = updates)"; head -20 /root/perf2bm-fresh.txt; rm -f /root/perf2bm-fresh.txt
free -m; df -h / | tail -1
