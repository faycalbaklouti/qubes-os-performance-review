#!/bin/bash
# perf2bm phase C (dom0, churn stopped): scenario 8 again, each arm after a fresh boot of perf2bm-qm-i7,
# because in phase B the stock run started with i7's memory/meminfo still at the patched run's last value.
set -u
Q=/root/perf2bm-qm
exec >> $Q/runs/phaseC.log 2>&1
trap '$Q/bin/arm.sh restore; echo "PHASE_C_EXIT $(date -u +%FT%TZ)"' EXIT
. $Q/bin/lib.sh
fresh_i7() {
  echo "== $(date -u +%FT%TZ) i7 restart: $(timed timeout 120 qvm-shutdown --wait --timeout 100 perf2bm-qm-i7) / $(timed timeout 300 qvm-start perf2bm-qm-i7)"
  QT=60 qrun perf2bm-qm-i7 'systemd-run -q --unit=perf2bm-qsamp python3 /home/user/perf2bm/qsamp.py; echo "meminfo=$(xenstore-read memory/meminfo) writer=$(systemctl is-active qubes-meminfo-writer)"'
  sleep 20
}
run() { echo "== $(date -u +%FT%TZ) $*"; $Q/bin/scen.sh "$@"; echo "== $(date -u +%FT%TZ) end $1 $(ls $Q/runs/$1/done 2>&1)"; }
fresh_i7; run s8b-stock stock $Q/qmemman-info.conf act-s8.sh
fresh_i7; run s8b-patched patched $Q/qmemman-info.conf act-s8.sh
echo "PHASE_C_DONE $(date -u +%FT%TZ)"
