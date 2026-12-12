: perf2b2-appmenus-lab2 P1 post-readback
export SYSTEMD_PAGER=cat PAGER=cat
. /tmp/perf2b2-appmenus-lab2/window.env; echo "T0=$T0 T1=$T1 now=$(date -u +%FT%T.%3NZ)"
D=/usr/lib/python3.13/site-packages/qubesappmenusext
sha256sum $D/__init__.py $D/__pycache__/*; stat -c '%i %h %A %U:%G %s %Y %n' $D/__init__.py $D/__pycache__/*
od -A d -t x1 -N 16 $D/__pycache__/__init__.cpython-313.pyc
rpm -V qubes-desktop-linux-common; echo "rpmV rc=$?"
command ls -la /root/qubesappmenusext-__init__.py.stock; sha256sum /root/qubesappmenusext-__init__.py.stock
systemctl is-active qubesd qubes-qmemman qubes-qrexec-policy-daemon; systemctl --no-pager show -p MainPID,ActiveEnterTimestamp qubesd
N=$(command grep --color=never -oE 'disposable disp[0-9]+' /home/user/appmenus-live/live-check.out | awk '{print $2}' | tr '\n' ' '); echo "my disposables: $N"
P=perf2b2-am-ctl; for q in $N; do P="$P|$q"; done; echo "name pattern: $P"
for q in $N perf2b2-am-ctl-stock perf2b2-am-ctl-patched; do qvm-check "$q" < /dev/null 2>&1; done
qvm-ls --raw-data --fields NAME,STATE,CLASS < /dev/null | command grep --color=never -vE '^(anon-whonix|debian-13-xfce|default-dvm|default-mgmt-dvm|dom0|fedora-44-xfce|personal|qdb-test|qrx-dst|qrx-src|sys-firewall|sys-net|sys-usb|sys-whonix|untrusted|vault|whonix-gateway-18|whonix-workstation-18|whonix-workstation-18-dvm|work)\|' || echo "(no qubes beyond the baseline 20)"
lvs --noheadings -o lv_name 2>/dev/null | command grep --color=never -E "$P" || echo "(no LVs of my qubes)"
J() { journalctl --no-pager --since @$T0 --until @$T1 "$@"; }
echo "-- qubesd lines in window: $(J -u qubesd -o cat | wc -l); tracebacks: $(J -u qubesd -o cat | command grep --color=never -c Traceback)"
echo "-- vm.<name> loggers in window"; J -u qubesd -o cat | command grep --color=never -oE 'vm\.[A-Za-z0-9_.-]+:' | sort | uniq -c
echo "-- appmenus lines per qube in window"; J -u qubesd -o cat | command grep --color=never -oE "(Updating|Removing) appmenus for '[^']+'" | sort | uniq -c
echo "-- sudo commands in window"; J -o cat _COMM=sudo | command grep --color=never -oE 'PWD=.*' | sort | uniq -c
echo "-- sshd/su/login lines in window: $(J -o cat _COMM=sshd _COMM=su _COMM=login | wc -l)"; J -o short-iso _COMM=sshd _COMM=su _COMM=login | head -n 5
echo "-- runuser session lines in window: $(J -o cat _COMM=runuser | wc -l)"
echo "-- qrexec policy lines in window: $(J -u qubes-qrexec-policy-daemon -o cat | wc -l)"; J -u qubes-qrexec-policy-daemon -o short-iso | head -n 20
echo "-- menu leftovers of my qubes"; Q=$(echo "$P" | sed 's/-/_d/g'); command ls -1 /home/user/.local/share/qubes-appmenus/ /home/user/.config/menus/applications-merged/ /home/user/.local/share/applications/ /home/user/.local/share/desktop-directories/ 2>/dev/null | command grep --color=never -E "$Q|$P" || echo "(none)"
echo "-- live-check.out"; cat /home/user/appmenus-live/live-check.out
