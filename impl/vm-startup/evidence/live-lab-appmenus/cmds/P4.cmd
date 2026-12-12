: perf2b2-appmenus-lab2 P4 final-readback
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
qvm-ls --raw-data --fields NAME,STATE,CLASS < /dev/null | command grep --color=never -E '^(perf2b2|disp[0-9])' || echo "perf2b2/disp qubes: none"
qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null
lvs --noheadings -o lv_name 2>/dev/null | command grep --color=never -E 'perf2b2|disp[0-9]' || echo "perf2b2/disp LVs: none"
D=/usr/lib/python3.13/site-packages/qubesappmenusext
sha256sum $D/__init__.py $D/__pycache__/*; stat -c '%i %h %A %U:%G %s %Y %n' $D/__init__.py $D/__pycache__/*
rpm -V qubes-desktop-linux-common; echo "rpmV rc=$?"
systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon xenstored xenconsoled; systemctl --no-pager show -p MainPID,ActiveEnterTimestamp qubesd
command ls -la /root/qubesappmenusext-__init__.py.stock /home/user/appmenus-live /tmp/perf2b2-appmenus-lab2 2>&1
command ls -1 /home/user/.local/share/qubes-appmenus/ | command grep --color=never -E 'perf2b2|disp[0-9]' || echo "appmenus dirs perf2b2/disp: none"
command ls -1 /home/user/.config/menus/applications-merged/ /home/user/.local/share/applications/ /home/user/.local/share/desktop-directories/ | command grep --color=never -E 'perf2b2_dam|perf2b2-am|disp[0-9]' || echo "menu files perf2b2-am/disp: none"
echo "-- files newer than T0 (excluding dirs and ~/.cache)"; find /home/user /root /var/log/qubes /var/log/xen /var/log/libvirt /tmp /var/tmp -xdev -newermt @1796836639 -not -type d -not -path '/home/user/.cache/*' -printf '%TT %y %s [%p]\n' 2>/dev/null | sort | head -n 40
who
