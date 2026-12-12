: perf2b2-appmenus-lab2 baseline
export SYSTEMD_PAGER=cat PAGER=cat
date -u +%FT%T.%3NZ
D=/usr/lib/python3.13/site-packages/qubesappmenusext
od -A d -t x1 -N 16 $D/__pycache__/__init__.cpython-313.pyc
stat -c '%i %h %A %U:%G %s %Y %n' $D/__init__.py $D/__pycache__/*
python3 -c 'import importlib.util,sys; print("magic", importlib.util.MAGIC_NUMBER.hex(), "optimize", sys.flags.optimize, "dont_write_bytecode", sys.dont_write_bytecode)'
systemctl --no-pager show -p MainPID,ActiveEnterTimestamp qubesd
echo "-- user menu dirs"; command ls -1 /home/user/.local/share/qubes-appmenus/ | tr '\n' ' '; echo
echo "-- applications-merged perf2b2/disp"; command ls -1 /home/user/.config/menus/applications-merged/ | command grep --color=never -E 'perf2b2|disp[0-9]' || echo "(none)"
echo "applications count $(command ls -1 /home/user/.local/share/applications/ | wc -l)"; command ls -1 /home/user/.local/share/applications/ | command grep --color=never -E "disp[0-9]|perf2b2" || echo "(no disp/perf2b2 entries)"
echo "-- desktop-directories perf2b2/disp"; command ls -1 /home/user/.local/share/desktop-directories/ 2>&1 | command grep --color=never -E 'perf2b2|disp[0-9]' || echo "(none)"
who
qvm-ls --raw-data --fields NAME < /dev/null | command grep --color=never -E '^(perf2b2|disp[0-9])' || echo "perf2b2/disp qubes: none"
qvm-ls --running --raw-data --fields NAME,STATE,CLASS < /dev/null
