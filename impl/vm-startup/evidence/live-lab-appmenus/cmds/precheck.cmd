: perf2b2-appmenus-lab2 precheck
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
rpm -q qubes-desktop-linux-common qubes-core-dom0 qubes-core-admin-client python3-qubesadmin qubes-core-dom0-linux qubes-core-qrexec-dom0 qubes-utils xen xen-hypervisor python3 2>&1
uname -r; cat /etc/qubes-release
xl info 2>/dev/null | grep -E '^(xen_version|xen_extra|cc_compile_date|total_memory|free_memory)'
echo "-- rpm -qa --last (10)"; rpm -qa --last | head -n 10
D=/usr/lib/python3.13/site-packages/qubesappmenusext
rpm -qf $D/__init__.py
python3 -c 'import qubesappmenusext; print(qubesappmenusext.__file__)'
sha256sum $D/__init__.py $D/__pycache__/*
stat -c '%i %h %A %U:%G %s %Y %n' $D/__init__.py $D/__pycache__/*
rpm -V qubes-desktop-linux-common; echo "rpmV rc=$?"
echo "-- services"; systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon xenstored xenconsoled
systemctl --no-pager show -p MainPID,ActiveEnterTimestamp,Environment,DropInPaths qubesd qubes-qmemman
for s in qubesd qubes-qmemman; do p=$(systemctl show -p MainPID --value $s); echo "$s pid=$p cmdline: $(tr '\0' ' ' < /proc/$p/cmdline) PYTHONPATH=[$(tr '\0' '\n' < /proc/$p/environ | grep '^PYTHONPATH=')]"; done
echo "-- who"; who; loginctl --no-pager list-sessions 2>&1 | head -n 12
echo "-- all qubes"; qvm-ls --raw-data --fields NAME,STATE,CLASS,TEMPLATE < /dev/null
echo "-- perf2b2/disp qubes"; qvm-ls --raw-data --fields NAME < /dev/null | grep -E '^(perf2b2|disp[0-9])' || echo "none"
echo "-- running"; qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null
echo "-- global prefs"; echo "default_dispvm=[$(qubes-prefs default_dispvm < /dev/null 2>&1)] updatevm=[$(qubes-prefs updatevm < /dev/null 2>&1)]"
echo "-- dom0 features"; qvm-features dom0 < /dev/null
echo "-- default-dvm prefs"; for p in klass template template_for_dispvms guivm qrexec_timeout netvm label; do echo "$p=$(qvm-prefs default-dvm $p < /dev/null 2>&1)"; done
echo "-- default-dvm features"; qvm-features default-dvm < /dev/null
echo "-- names the check will use"; for q in am-ctl-stock am-ctl-patched perf2b2-am-ctl-stock perf2b2-am-ctl-patched; do qvm-check "$q" < /dev/null 2>&1; done
echo "-- work paths"; ls -la /root/qubesappmenusext-__init__.py.stock /home/user/appmenus-live /tmp/perf2b2-appmenus-lab2 /tmp/perf2b2-appmenus 2>&1
echo "-- user menu dirs"; ls -1 /home/user/.local/share/qubes-appmenus/ | tr '\n' ' '; echo; ls -1 /home/user/.config/menus/applications-merged/ | tr '\n' ' '; echo
echo "-- logs disp/perf2b2-am"; ls -la --time-style=full-iso /var/log/qubes/ /var/log/xen/console/ /var/log/libvirt/libxl/ 2>&1 | grep -E "disp[0-9]|perf2b2-am" || echo "(none)"
echo "-- qubesd tracebacks since boot: $(journalctl --no-pager -b -u qubesd -o cat | grep -c Traceback)"
echo "-- dnf/rpm/update processes"; pgrep -af 'dnf|rpm |qubes-dom0-update|qvm-' || echo none
date -u +%FT%T.%3NZ
