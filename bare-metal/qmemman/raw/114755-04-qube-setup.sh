
set -u
Q=/root/perf2bm-qm
for n in c1 c2 c3 i1 i2 i3 i4 i5 i6 i7; do
  q=perf2bm-qm-$n
  timeout 60 qvm-run -p -u root $q 'mkdir -p /home/user/perf2bm && cat > /home/user/perf2bm/qsamp.py' < $Q/bin/qsamp.py
  timeout 60 qvm-run -p -u root $q 'cat > /home/user/perf2bm/churn.py' < $Q/bin/churn.py
  timeout 60 qvm-run -p -u root $q 'cd /home/user/perf2bm && sha256sum qsamp.py churn.py | tr "\n" " " && systemd-run -q --unit=perf2bm-qsamp python3 /home/user/perf2bm/qsamp.py && echo "balloon_pid=$(pgrep -x xen-balloon)"' < /dev/null | sed "s/^/$q /"
done
for n in c1 c2 c3; do
  timeout 60 qvm-run -p -u root perf2bm-qm-$n 'systemd-run -q --unit=perf2bm-churn python3 /home/user/perf2bm/churn.py; sleep 1; echo "churn $(systemctl is-active perf2bm-churn) $(date -u +%T)"' < /dev/null | sed "s/^/perf2bm-qm-$n /"
done
echo "== guest versions (i1)"
timeout 60 qvm-run -p -u root perf2bm-qm-i1 'uname -r; rpm -q qubes-core-agent qubes-gui-agent qubes-utils qubes-core-qrexec-vm firefox xen-runtime xen-libs 2>&1; command -v xenstore-write xenstore-read firefox stress-ng; swapon --show; free -m; systemctl is-active qubes-meminfo-writer; tail -2 /home/user/perf2bm/qsamp.log' < /dev/null
