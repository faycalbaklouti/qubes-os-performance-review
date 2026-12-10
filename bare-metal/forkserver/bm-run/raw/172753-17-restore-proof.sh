set -u
echo "== stock receipt after the forkserver lane $(date -u +%FT%TZ) on $(uname -n)"
echo "-- what this lane changed in dom0, and how it was put back"
cat <<'EOF'
1. Qubes p2f-tpl-a/-b (clones of fedora-44-xfce), p2f-app-a/-b, p2f-dvm-a/-b (preload-dispvm-max=1), p2f-cold-a/-b, all tagged
   perf2fork, and the disposables made from them: removed by kit/90-restore.sh.
2. /root/perf2fork (kit payload, setup logs, results): copied to AWS, then deleted by kit/90-restore.sh --purge.
3. dom0 screen saver (found active since 16:48, not locked, xset s 600 300, DPMS enabled 600/0/900, monitor off):
   xset dpms force on, xset s reset, xset s off, xset -dpms, xfce4-screensaver-command --deactivate, and a
   --poke loop every 30 s (/tmp/perf2fork-ss). Put back with xset s 600 300, +dpms, dpms 600 0 900, --activate,
   dpms force off; loop stopped and /tmp/perf2fork-ss removed (scripts 03-ss-off, 08-ss-restore).
4. Temporary copies of lane scripts (/root/perf2fork-lane-script.*): each removed right after it ran.
Nothing was installed, swapped or edited in dom0 packages or in fedora-44-xfce; fedora-44-xfce was never started.
EOF
echo "-- qvm-ls"; qvm-ls 2>&1 | grep -v '^please wait'
echo "-- qvm-ls --running"; qvm-ls --running 2>&1 | grep -v '^please wait'
echo "-- xl list"; xl list
echo "-- qubes named p2f-* or disp<N>: $(qvm-ls --raw-list | grep -cE '^(p2f-|disp[0-9])')"
echo "-- LVs (names; before the lane: root root-pool swap vm-default-dvm-private vm-fedora-44-xfce-private vm-fedora-44-xfce-private-1796901241-back vm-fedora-44-xfce-private-1796902518-back vm-fedora-44-xfce-root vm-fedora-44-xfce-root-1796901241-back vm-fedora-44-xfce-root-1796902518-back vm-pool)"
lvs --noheadings -o lv_name qubes_dom0 | sort | tr -s ' ' | tr '\n' ' '; echo
echo "p2f LVs: $(lvs --noheadings -o lv_name qubes_dom0 | grep -c p2f)"
echo "-- dom0 files: $(ls -d /root/perf2fork /tmp/perf2fork-ss 2>&1 | tr '\n' ' ')"
echo "-- other lane temp scripts in /root: $(ls /root | grep perf2fork-lane-script | grep -v -c "$(basename "$0")")"
echo "-- poke loops left: $(pgrep -fc 'screensaver-command --poke|perf2fork-ss' || true)"
echo "-- rpm -V (dom0 packages the lane relies on; before the lane: only .M....... /var/run/qubes)"
rpm -V qubes-core-dom0 qubes-core-admin-client python3-qubesadmin qubes-gui-daemon qubes-gui-dom0 qubes-core-qrexec-dom0 xfwm4 xfce4-screensaver; echo "rpm -V rc=$?"
echo "-- features"; echo "dom0: $(qvm-features dom0 | wc -l) entries"; echo "default-dvm:"; qvm-features default-dvm
echo "-- qubesd journal since 16:57 UTC: fedora-44-xfce start lines: $(journalctl --since '2026-12-10 16:57:00' --no-pager -u qubesd | grep -cE 'vm\.fedora-44-xfce: (Starting|Activating)')"
echo "-- fedora-44-xfce now (compared on AWS with the preflight snapshot)"
echo "----- prefs"; qvm-prefs fedora-44-xfce
echo "----- features"; qvm-features fedora-44-xfce
echo "----- root volume"; qvm-volume info fedora-44-xfce:root 2>&1
echo "----- end"
echo "-- services"; systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon xenstored xenconsoled virtxend qubes-db-dom0 lightdm | tr '\n' ' '; echo
echo "-- qmemmand (before: pid 42174)"; pgrep -af qmemman
echo "-- dom0 X session (before: Xorg 1973, xfce4-session 2040, qvm-start-daemon 2220)"; pgrep -a -x Xorg; pgrep -a -u user -x xfce4-session; pgrep -af qvm-start-daemon
echo "-- perf2 systemd units: $(systemctl list-units --all --no-legend --plain 'perf2*' | wc -l)"
echo "-- versions"; rpm -q xen-hypervisor qubes-core-dom0 qubes-core-admin-client qubes-gui-daemon qubes-gui-dom0 qubes-core-qrexec-dom0 | tr '\n' ' '; echo; echo "running kernel $(uname -r)"
echo "-- dom0 freshness, current + security-testing"
timeout 400 dnf5 --setopt=reposdir=/etc/yum.repos.d --enablerepo=qubes-dom0-security-testing --setopt=fedora.skip_if_unavailable=True --setopt=updates.skip_if_unavailable=True --refresh -q check-upgrade > /root/perf2fork-freshness.txt 2>&1
echo "check-upgrade rc=$? (0 = nothing newer, 100 = updates available)"; head -20 /root/perf2fork-freshness.txt; rm -f /root/perf2fork-freshness.txt
