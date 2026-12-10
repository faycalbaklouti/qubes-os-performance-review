
echo "== grower swap"; timeout 60 qvm-run -p -u root perf2bm-qm-g 'grep -E "MemTotal|SwapTotal|SwapFree" /proc/meminfo; swapon --show --noheadings'
echo "== systemstate.py mem_max source"; grep -n "hotplug-max\|static-max\|mem_max =" /usr/lib/python3.13/site-packages/qubes/qmemman/systemstate.py
echo "== templatevm.py maxmem handler"; sed -n '160,185p' /usr/lib/python3.13/site-packages/qubes/vm/templatevm.py
echo "== qsamp header"; head -12 /root/perf2bm-qm/bin/qsamp.py
echo "== collect-guest.sh"; head -20 /root/perf2bm-qm/bin/collect-guest.sh
