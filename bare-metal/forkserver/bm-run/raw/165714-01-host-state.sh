set -u
echo "== host state check before the forkserver lane $(date -u +%FT%TZ) on $(uname -n)"
echo "-- qvm-ls"; qvm-ls 2>&1 | grep -v '^please wait'
echo "-- qvm-ls --running"; qvm-ls --running 2>&1 | grep -v '^please wait'
echo "-- xl list"; xl list
echo "-- qubes named p2f-* or perf2*"; qvm-ls --raw-list | grep -E '^(p2f-|perf2)' || echo "(none)"
echo "-- /root"; ls -la /root
echo "-- /root/perf2fork"; ls -la /root/perf2fork 2>&1
echo "-- /tmp perf2*"; ls -d /tmp/perf2* 2>&1
echo "-- dom0 features"; qvm-features dom0
echo "-- default-dvm features"; qvm-features default-dvm
echo "-- fedora-44-xfce features (template-*)"; qvm-features fedora-44-xfce | grep -E '^(template-|os-|supported-service.qubes-|qrexec|gui)' | head -30
echo "-- default_dispvm=$(qubes-prefs default_dispvm)"
echo "-- template update unit: $(systemctl is-active perf2bm-tplupdate 2>&1)"; grep -h TEMPLATE_UPDATE_RC /root/perf2bm/tplupdate.out 2>&1 | tail -n 2
echo "-- versions"; rpm -q xen-hypervisor qubes-core-dom0 qubes-core-admin-client python3-qubesadmin qubes-gui-daemon qubes-gui-dom0 qubes-core-qrexec-dom0 xfwm4 xfce4-screensaver kernel | tr '\n' ' '; echo; echo "running kernel $(uname -r)"
xl info | grep -E '^(xen_version|xen_commandline|nr_cpus|total_memory|free_memory)'
echo "-- rpm -V (dom0 packages the lane relies on)"; rpm -V qubes-core-dom0 qubes-core-admin-client python3-qubesadmin qubes-gui-daemon qubes-gui-dom0 qubes-core-qrexec-dom0 xfwm4 xfce4-screensaver; echo "rpm -V rc=$?"
echo "-- services"; systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon xenstored xenconsoled virtxend qubes-db-dom0 lightdm | tr '\n' ' '; echo
echo "-- qmemmand"; pgrep -af qmemman
echo "-- perf2 systemd units"; systemctl list-units --all --no-legend --plain 'perf2*' 2>&1 | head
echo "-- dom0 X session"; pgrep -a -x Xorg; pgrep -a -u user -x xfce4-session; pgrep -af qvm-start-daemon
echo "-- ssh connections into dom0"; ss -tn state established '( sport = :22 )'
echo "-- who"; who
echo "-- load"; cat /proc/loadavg
echo "-- LVs (names)"; lvs --noheadings -o lv_name qubes_dom0 | sort | tr -s ' ' | tr '\n' ' '; echo
