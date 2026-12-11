# perf2bm scenario helpers (dom0), sourced by scen.sh and the act-*.sh scripts.
Q=/root/perf2bm-s3br
mono() { python3 -c 'import time; print("%.6f" % time.monotonic())'; }
mark() { echo "MARK $1 mono=$(mono) wall=$(date +%s.%N) ${2:-}"; }
qrun() { timeout "${QT:-120}" qvm-run -p -u root "$@" < /dev/null; }
churn_stop() {
  for n in c1 c2 c3; do echo "perf2bm-qm-$n churn: $(qrun perf2bm-qm-$n 'systemctl stop perf2bm-churn 2>/dev/null; systemctl is-active perf2bm-churn')"; done
}
churn_start() {
  for n in c1 c2 c3; do echo "perf2bm-qm-$n churn: $(qrun perf2bm-qm-$n 'systemctl is-active -q perf2bm-churn || systemd-run -q --unit=perf2bm-churn python3 /home/user/perf2bm/churn.py; systemctl is-active perf2bm-churn')"; done
}
timed() {
  local t0 t1 rc
  t0=$(date +%s.%N); "$@" < /dev/null; rc=$?; t1=$(date +%s.%N)
  echo "rc=$rc secs=$(python3 -c "print('%.3f' % ($t1 - $t0))")"
}
