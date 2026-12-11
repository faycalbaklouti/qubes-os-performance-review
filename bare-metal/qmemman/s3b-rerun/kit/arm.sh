#!/bin/bash
# perf2bm qmemman lane (dom0): switch the memory daemon between arms.
#   arm.sh start NAME stock|patched|fix CONF  stop qubes-qmemman and other perf2bm-qmd-* units, start unit
#                                            perf2bm-qmd-NAME ("patched" runs $Q/overlay, "fix" runs $Q/overlay-fix)
#   arm.sh restore                        stop every perf2bm-qmd-* unit, start qubes-qmemman
#   arm.sh failsafe MINUTES               (re)arm a detached timer that runs "arm.sh restore"
#   arm.sh failsafe-off
set -u
Q=/root/perf2bm-s3br
stop_test_units() {
  for u in $(systemctl list-units --all --plain --no-legend 'perf2bm-qmd-*' | awk '{print $1}'); do
    systemctl stop "$u"; systemctl reset-failed "$u" 2>/dev/null; echo "stopped $u"
  done
}
case "$1" in
start)
  name=$2; kind=$3; conf=$4
  case "$kind" in
  stock) env=() ;;
  patched) env=(-E "PYTHONPATH=$Q/overlay") ;;
  fix) env=(-E "PYTHONPATH=$Q/overlay-fix") ;;
  *) echo "arm.sh: unknown kind '$kind'"; exit 2 ;;
  esac
  if [ "$kind" != stock ] && [ ! -d "${env[1]#PYTHONPATH=}/qubes/qmemman" ]; then
    echo "arm.sh: overlay for '$kind' missing: ${env[1]#PYTHONPATH=}"; exit 2
  fi
  systemctl stop qubes-qmemman
  stop_test_units
  read -r -a props <<< "${ARM_PROPS:-}"
  systemd-run --unit="perf2bm-qmd-$name" -p Type=notify "${props[@]}" "${env[@]}" /usr/bin/qmemmand -c "$conf"
  rc=$?
  p=$(systemctl show -p MainPID --value perf2bm-qmd-$name)
  echo "arm=$name kind=$kind rc=$rc pid=$p active=$(systemctl is-active perf2bm-qmd-$name) stock_service=$(systemctl is-active qubes-qmemman) mono=$(cut -d' ' -f1 /proc/uptime)"
  echo "environ: $(tr '\0' '\n' < /proc/$p/environ | grep -E '^PYTHONPATH=' || echo 'PYTHONPATH unset')"
  echo "cmdline: $(tr '\0' ' ' < /proc/$p/cmdline)"
  exit "$rc"
  ;;
restore)
  stop_test_units
  systemctl start qubes-qmemman
  echo "restore: qubes-qmemman=$(systemctl is-active qubes-qmemman) pid=$(systemctl show -p MainPID --value qubes-qmemman)"
  ;;
failsafe)
  systemctl stop perf2bm-qm-failsafe.timer 2>/dev/null
  systemctl reset-failed perf2bm-qm-failsafe.service 2>/dev/null
  systemd-run --unit=perf2bm-qm-failsafe --on-active=${2}min $Q/bin/arm.sh restore
  systemctl list-timers --all --no-pager perf2bm-qm-failsafe.timer | head -3
  ;;
failsafe-off)
  systemctl stop perf2bm-qm-failsafe.timer 2>/dev/null; echo "failsafe off"
  ;;
*) echo "usage"; exit 2;;
esac
