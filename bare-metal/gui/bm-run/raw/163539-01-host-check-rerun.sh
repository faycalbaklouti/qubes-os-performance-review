set -u
echo "== host state check (read-only) $(date -u +%FT%TZ)"
echo "-- qvm-ls"; qvm-ls 2>&1 | grep -v '^please wait'
echo "-- qvm-ls --running"; qvm-ls --running 2>&1 | grep -v '^please wait'
echo "-- xl list"; xl list
echo "-- versions"; echo "uname -r: $(uname -r)"
rpm -q qubes-release xen xen-hypervisor xen-libs kernel kernel-latest qubes-core-dom0 qubes-core-admin-client qubes-gui-daemon qubes-gui-dom0 xorg-x11-server-Xorg python3-xlib xdotool 2>&1
xl info | grep -E '^(xen_version|xen_extra|nr_cpus|total_memory|free_memory|xen_commandline)'
echo "-- template update service"; systemctl is-active perf2bm-tplupdate; grep -E 'TEMPLATE_UPDATE_RC' /root/perf2bm/tplupdate.out
echo "-- default-dvm features"; qvm-features default-dvm
echo "-- dom0 features: $(qvm-features dom0 | wc -l) entries"
echo "-- fedora-44-xfce prefs"; for p in memory maxmem vcpus kernel virt_mode netvm; do printf '%s=%s ' "$p" "$(qvm-prefs fedora-44-xfce $p)"; done; echo
echo "-- perf2bm units/timers"; systemctl list-units --all --no-legend --plain 'perf2bm*'; systemctl list-timers --all --no-legend 'perf2bm*'
echo "-- perf2bm LVs: $(lvs --noheadings -o lv_name qubes_dom0 | grep -c perf2bm)"
echo "-- /root"; ls -la /root
echo "-- kit scratch /tmp/perf2bm-d0"; ls -la /tmp/perf2bm-d0 2>&1 | head -5
echo "-- logins"; who; pgrep -a sshd | grep -v -- '-D' | head
echo "-- session"; pgrep -a -x Xorg; pgrep -a -u user -x xfce4-session; systemctl is-active lightdm qubesd qubes-qmemman qubes-qrexec-policy-daemon
echo "-- load"; uptime; free -m; df -h /tmp / | sed 1d
echo "-- cpufreq"; xenpm get-cpufreq-para 0 2>&1 | grep -E 'driver|governor|current_frequency|turbo'
echo "-- rpm -V qubes-core-dom0 (swapped by the qmemman lane)"; rpm -V qubes-core-dom0; echo "rc=$?"
