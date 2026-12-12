: perf2b2-appmenus-lab2 P3 restore
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ; . /tmp/perf2b2-appmenus-lab2/window.env; echo "T0=$T0 T1=$T1"
D=/usr/lib/python3.13/site-packages/qubesappmenusext
S=$(sha256sum < $D/__init__.py | cut -d' ' -f1); echo "ext sha256 $S"; [ "$S" = 43514622494ae967230165cf2bc256ecfbfcc3612ebac8b7bcf506b88bbfbbf5 ] && echo "EXT_IS_STOCK yes" || echo "EXT_IS_STOCK NO"
echo "-- pyc before"; stat -c '%i %h %s %Y %n' $D/__pycache__/*; sha256sum $D/__pycache__/*
O1=$(sha256sum < $D/__pycache__/__init__.cpython-313.opt-1.pyc | cut -d' ' -f1); echo "opt-1 pyc $O1"
if [ "$O1" = c6afebddcd80d9f6896be0eed7a0cf625c47e7c71b9648727fdbe0ff34d35aa6 ]; then ln -f $D/__pycache__/__init__.cpython-313.opt-1.pyc $D/__pycache__/__init__.cpython-313.pyc; echo "ln rc=$?"; else echo "opt-1 pyc not stock: no relink"; fi
echo "-- pyc after"; stat -c '%i %h %s %Y %n' $D/__pycache__/*; sha256sum $D/__pycache__/*
rpm -V qubes-desktop-linux-common; echo "rpmV rc=$?"
N=$(command grep --color=never -oE 'disposable disp[0-9]+' /home/user/appmenus-live/live-check.out | awk '{print $2}' | tr '\n' ' '); echo "my disposables: $N"
P=perf2b2-am-ctl; for q in $N; do P="$P|$q"; done; echo "name pattern: $P"
for q in $N perf2b2-am-ctl-stock perf2b2-am-ctl-patched; do for f in /var/log/qubes/*.$q.log /var/log/xen/console/guest-$q.log /var/log/libvirt/libxl/$q.log; do [ -e "$f" ] || continue; b=$(stat -c %W "$f"); if [ "$b" -ge "$T0" ]; then command rm -f "$f" && echo "removed $f (born $b)"; else echo "kept pre-existing $f (born $b)"; fi; done; done
for f in /home/user/.config/menus/applications-merged/user-qubes-vm-directory_perf2b2_dam_dctl_d*.menu; do [ -e "$f" ] || continue; b=$(stat -c %W "$f"); if [ "$b" -ge "$T0" ]; then command rm -f "$f" && echo "removed $f (born $b)"; else echo "kept pre-existing $f (born $b)"; fi; done
command rm -f /root/qubesappmenusext-__init__.py.stock; echo "backup rm rc=$?"
command rm -rf /home/user/appmenus-live /tmp/perf2b2-appmenus-lab2; echo "workdirs rm rc=$?"
command ls -la /root/qubesappmenusext-__init__.py.stock /home/user/appmenus-live /tmp/perf2b2-appmenus-lab2 2>&1
