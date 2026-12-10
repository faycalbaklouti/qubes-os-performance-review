
date -u +%FT%TZ; uptime
echo "== tplupdate"; systemctl is-active perf2bm-tplupdate; systemctl status perf2bm-tplupdate --no-pager 2>&1 | head -8
ls -la /root/perf2bm/ 2>&1 | head -30
echo "-- tplupdate.out tail"; tail -n 15 /root/perf2bm/tplupdate.out 2>&1
echo "== qvm-ls"; qvm-ls 2>&1
echo "== running"; qvm-ls --running 2>&1; xl list
echo "== versions"; rpm -q qubes-core-dom0 qubes-core-dom0-linux xen xen-hypervisor xen-runtime python3-xen qubes-gui-daemon kernel kernel-latest qubes-utils 2>&1
uname -r; xl info | egrep 'xen_version|xen_extra|total_memory|free_memory|nr_cpus|xen_commandline|host|release|cc_compile_date|build_id' 
echo "== qmemman"; systemctl is-active qubes-qmemman; systemctl cat qubes-qmemman --no-pager; cat /etc/qubes/qmemman.conf
ls -la /usr/lib/python3*/site-packages/qubes/qmemman/ /usr/bin/qmemmand; sha256sum /usr/lib/python3*/site-packages/qubes/qmemman/*.py /usr/lib/python3*/site-packages/qubes/tools/qmemmand.py /usr/bin/qmemmand /etc/qubes/qmemman.conf
rpm -V qubes-core-dom0; echo "rpmV rc=$?"
echo "== other activity"; systemctl list-units --no-pager --type=service --state=running | egrep -v '^ *(UNIT|LOAD|ACTIVE|SUB)' | head -60
ps -eo pid,etime,args --sort=start_time | egrep -i 'perf2|dnf|rpm|qvm-|stress|python' | grep -v egrep | head -30
free -m; df -h / /tmp /var/tmp | cat; which patch stress-ng 2>&1
