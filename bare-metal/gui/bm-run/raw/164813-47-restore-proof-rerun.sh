set -u
echo "== stock receipt after the rerun $(date -u +%FT%TZ)"
echo "-- qvm-ls"; qvm-ls 2>&1 | grep -v '^please wait'
echo "-- qvm-ls --running"; qvm-ls --running 2>&1 | grep -v '^please wait'
echo "-- xl list"; xl list
echo "-- throwaway qube, its volumes, dom0 scratch dirs, temp scripts"
qvm-check perf2bm-gui-1 2>&1
echo "perf2bm LVs: $(lvs --noheadings -o lv_name qubes_dom0 | grep -c perf2bm)"
ls -d /tmp/perf2bm-d0 /tmp/perf2bm-ss 2>&1
echo "other perf2bm-gui temp scripts in /root: $(ls /root | grep perf2bm-gui-script | grep -v -c "$(basename "$0")")"
echo "-- poke loops or inhibitors left: $(pgrep -fc 'screensaver-command --poke|perf2bm-ss' || true)"
echo "-- dom0 GUI packages (nothing installed or swapped in dom0)"
rpm -V qubes-gui-daemon qubes-gui-dom0 xorg-x11-server-Xorg xfwm4 python3-xlib xdotool; echo "rpm -V rc=$?"
echo "-- features"; echo "dom0: $(qvm-features dom0 | wc -l) entries"; qvm-features default-dvm
echo "-- template fedora-44-xfce not started by this rerun (since 16:33 UTC)"
echo "qubesd journal lines naming fedora-44-xfce since 16:33: $(journalctl --since '2026-12-10 16:33:00' --no-pager -u qubesd | grep -c 'fedora-44-xfce')"
echo "-- services"; systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon xenstored xenconsoled virtxend qubes-db-dom0 lightdm | tr '\n' ' '; echo
echo "-- dom0 X session is the same one (Xorg 1973, xfce4-session 2040)"; pgrep -a -x Xorg; pgrep -u user -x xfce4-session
echo "-- perf2bm units: $(systemctl list-units --all --no-legend --plain 'perf2bm*' | wc -l)"
echo "-- versions"; rpm -q xen-hypervisor qubes-core-dom0 qubes-gui-daemon qubes-gui-dom0 | tr '\n' ' '; echo; echo "running kernel $(uname -r)"
echo "-- dom0 freshness, current + security-testing"
timeout 400 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True --refresh -q check-upgrade > /root/perf2bm-gui-freshness.txt 2>&1
echo "check-upgrade rc=$? (0 = nothing newer, 100 = updates available)"; head -20 /root/perf2bm-gui-freshness.txt; rm -f /root/perf2bm-gui-freshness.txt
