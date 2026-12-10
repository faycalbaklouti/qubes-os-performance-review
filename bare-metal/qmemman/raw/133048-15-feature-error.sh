
journalctl -u qubesd --since "2026-12-10 13:30:20" --until "2026-12-10 13:30:30" --no-pager -o short-iso | tail -25 | cut -c1-260
echo "== temp scripts left"; ls /root | grep -c '^perf2bm-qm-script' ; ls /root
echo "== qubesd"; systemctl is-active qubesd; qvm-features default-dvm
grep -n '"preload-dispvm"' /usr/lib/python3.13/site-packages/qubes/vm/mix/dvmtemplate.py /usr/lib/python3.13/site-packages/qubes/api/admin.py 2>/dev/null | head; grep -rn 'domain-feature-delete:preload-dispvm"\|preload-dispvm.*not allowed\|ProtectedError\|"preload-dispvm"' /usr/lib/python3.13/site-packages/qubes/ext/*.py 2>/dev/null | head -5
