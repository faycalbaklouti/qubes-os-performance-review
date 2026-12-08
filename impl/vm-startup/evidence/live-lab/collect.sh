#!/bin/bash
# Read-only data collection inside pb-startup-1 (run as root, --no-gui)
J() { journalctl -b -o short-precise --no-pager "$@"; }
echo "== versions: $(rpm -q qubes-core-agent qubes-gui-agent qubes-core-qrexec-vm systemd | tr '\n' ' ')"
echo "== kernel: $(uname -r)  guest_type: $(cat /sys/hypervisor/guest_type)"
echo "== files: mount-dirs body $(tail -n +2 /usr/lib/qubes/init/mount-dirs.sh | sha256sum | cut -c1-16)" \
     "qubes-session body $(tail -n +2 /usr/bin/qubes-session | sha256sum | cut -c1-16)" \
     "desktop $(sha256sum < /etc/xdg/autostart/qubes-qrexec-fork-server.desktop | cut -c1-16)"
echo "== systemd-analyze: $(systemd-analyze 2>&1 | head -1)"
systemd-analyze critical-chain qubes-qrexec-agent.service 2>&1 | grep -E "qubes-mount-dirs|qubes-qrexec-agent" | head -3
echo "== reload lines (count $(J | grep -c 'Reload requested from client')):"
J | grep -E "Reload requested from client|Reloading finished" | head -6
echo "== state: $(systemctl is-system-running)  failed: $(systemctl --failed --no-legend --plain | wc -l)" \
     " units: $(systemctl list-units --all --no-legend --plain | wc -l)" \
     " md5(unit,active,sub): $(systemctl list-units --all --no-legend --plain | awk '{print $1, $3, $4}' | sort | md5sum | cut -c1-8)"
echo "== mounts: /home <- $(findmnt -n -o SOURCE /home)  /usr/local <- $(findmnt -n -o SOURCE /usr/local)"
echo "== session timeline:"
J | grep -E "Reached target qubes-graphical-session.target|Reached target graphical-session.target" | head -2
sock=/var/run/qubes/qrexec-server.user.sock
echo "fork server socket ctime: $(stat -c %z "$sock" 2>/dev/null)"
J | grep -E "qubes.WaitForSession|qubes.StartApp|pb-live" | head -4
echo "== fork server processes (cmdline /usr/bin/qrexec-fork-server):"
for p in $(pgrep -f -x /usr/bin/qrexec-fork-server); do
    echo "  pid $p ppid $(awk '/^PPid/{print $2}' /proc/$p/status) $(grep SigIgn /proc/$p/status | tr -s '\t' ' ')" \
         "start $(ps -o lstart= -p $p)"
done
echo "== autostart / session errors:"
grep -iE "fork|error|fail" /home/user/.xsession-errors 2>/dev/null | tail -5
