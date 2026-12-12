: perf2b2-appmenus-lab2 P2 collect
export SYSTEMD_PAGER=cat PAGER=cat
. /tmp/perf2b2-appmenus-lab2/window.env
O=/tmp/perf2b2-appmenus-lab2/out; command rm -rf $O; mkdir -p $O/qube-logs $O/menu-files
command cp -p /home/user/appmenus-live/live-check.out /tmp/perf2b2-appmenus-lab2/window.env $O/
journalctl --no-pager -u qubesd --since @$T0 --until @$T1 -o short-iso > $O/qubesd-journal-window.txt
journalctl --no-pager --since @$T0 --until @$T1 -o short-iso _COMM=sudo _COMM=sshd _COMM=su _COMM=login _COMM=runuser > $O/sessions-window.txt
journalctl --no-pager -u qubes-qrexec-policy-daemon --since @$T0 --until @$T1 -o short-iso > $O/qrexec-policy-window.txt
N=$(command grep --color=never -oE 'disposable disp[0-9]+' /home/user/appmenus-live/live-check.out | awk '{print $2}' | tr '\n' ' '); echo "my disposables: $N"
P=perf2b2-am-ctl; for q in $N; do P="$P|$q"; done; echo "name pattern: $P"
for q in $N perf2b2-am-ctl-stock perf2b2-am-ctl-patched; do for f in /var/log/qubes/*.$q.log /var/log/xen/console/guest-$q.log /var/log/libvirt/libxl/$q.log; do [ -e "$f" ] && command cp -p "$f" $O/qube-logs/ && echo "copied $f born=$(stat -c %W "$f")"; done; done
for f in /home/user/.config/menus/applications-merged/user-qubes-vm-directory_perf2b2_dam_dctl_d*.menu; do [ -e "$f" ] && command cp -p "$f" $O/menu-files/ && echo "copied $f born=$(stat -c %W "$f")"; done
cd $O && find . -type f -not -name SHA256SUMS | sort | xargs sha256sum > SHA256SUMS; cat SHA256SUMS
tar -czf /tmp/perf2b2-appmenus-lab2/out.tgz -C $O . && sha256sum /tmp/perf2b2-appmenus-lab2/out.tgz && wc -c < /tmp/perf2b2-appmenus-lab2/out.tgz
echo "B64BEGIN"; base64 -w 76 /tmp/perf2b2-appmenus-lab2/out.tgz; echo "B64END"
