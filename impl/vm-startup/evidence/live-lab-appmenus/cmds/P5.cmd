: perf2b2-appmenus-lab2 P5 leftovers-scan
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
find /var/lib/qubes /etc/qubes /usr/lib/python3.13/site-packages/qubesappmenusext /home/user/.local/share/qubes-appmenus /home/user/.config/menus -xdev -maxdepth 2 -newermt @1796836639 -printf '%TT %y %s [%p]\n' 2>/dev/null | sort | head -n 30
echo "-- qubesd tracebacks from T1 to now: $(journalctl --no-pager -u qubesd --since @1796836836 -o cat | command grep -c Traceback)"
echo "-- perf2b2 menu files of other nodes (left alone)"; command ls -1 /home/user/.config/menus/applications-merged/ | command grep --color=never perf2b2
qvm-ls --raw-data --fields NAME < /dev/null | wc -l
date -u +%FT%T.%3NZ
