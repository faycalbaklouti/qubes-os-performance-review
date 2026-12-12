#!/bin/bash
# desktop-linux-common#83 end to end: qubes-desktop-linux-common + qubes-menus RPMs of main 992d022c (before)
# and of PR head 9428ee94 (after), installed in turn in dom0, qubesd restarted so it loads the extension.
# Per arm: NRUN timed `qvm-run -p --dispvm=e2e-px2-dvm` starts (start, run, stop) with the qubesd appmenus
# lines per disposable, then a named disposable (regression). Run inside flock /root/e2e/LOCK.
set -u
cd /root/e2e/PX2; source ./lib.sh
NRUN=${1:-8}; DVM=e2e-px2-dvm
log "=== desktop-linux-common#83 e2e; lock held by pid $$"; versions
log "$DVM: template_for_dispvms=$(qvm-prefs $DVM template_for_dispvms) template=$(qvm-prefs $DVM template) memory=$(qvm-prefs $DVM memory) maxmem=$(qvm-prefs $DVM maxmem) guivm=$(qvm-prefs $DVM guivm); menu-items='$(qvm-features $DVM menu-items)'"
restore(){
  log "--- restore stock packages (trap)"
  rpmi $ST/qubes-desktop-linux-common-4.3.1-1.fc41.noarch.rpm $ST/qubes-menus-4.3.1-1.fc41.noarch.rpm
  restart_qubesd
  rpm -V qubes-desktop-linux-common qubes-menus && log "rpm -V qubes-desktop-linux-common qubes-menus: clean"
  versions
}
trap restore EXIT
calls(){ journalctl -u qubesd --since "@$1" --no-pager -o cat | grep -E "(Updating|Removing) appmenus for '$2'" ; }
for arm in before after; do
  [ $arm = before ] && T=px2base83 || T=px2pr83
  log "##### ARM $arm: $T ($(cat $R/$T/SOURCE_COMMIT))"; AS=$(date +%s)
  rpmi $R/$T/qubes-desktop-linux-common-4*.noarch.rpm $R/$T/qubes-menus-*.noarch.rpm; restart_qubesd
  log "[$arm] now: $(rpm -q qubes-desktop-linux-common qubes-menus | tr '\n' ' ')"
  rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' qubes-desktop-linux-common | grep -E 'qubesappmenusext/__init__.py$' | sed 's/^/      /'
  log "[$arm] warm-up disposable (not counted): $(qvm-run -p --dispvm=$DVM -- hostname 2>&1)"
  sleep 3
  for i in $(seq 1 $NRUN); do
    S0=$(date +%s); sleep 1
    S=$(date +%s.%N)
    h=$(qvm-run -p --dispvm=$DVM -- hostname 2>&1); rc=$?
    E=$(date +%s.%N)
    sleep 4
    c=$(calls $S0 "$h")
    log "[$arm] run $i: qvm-run --dispvm rc=$rc in $(awk "BEGIN{printf \"%.2f\", $E-$S}") s (start, run, shutdown), disposable $h: updates=$(echo "$c" | grep -c Updating) removals=$(echo "$c" | grep -c Removing)"
    sleep 2
  done
  S0=$(date +%s); sleep 1
  ND=e2e-px2-nd83
  qvm-create -q --class DispVM --template $DVM --label red $ND; qvm-start -q $ND; qvm-shutdown -q --wait $ND; qvm-remove -f $ND >/dev/null; sleep 3
  c=$(calls $S0 $ND)
  log "[$arm] named disposable $ND (create, start, stop, remove): updates=$(echo "$c" | grep -c Updating) removals=$(echo "$c" | grep -c Removing); exists now: $(qvm-check $ND 2>&1)"
  log "[$arm] qubesd tracebacks during this arm: $(journalctl -u qubesd --since "@$AS" --no-pager -o cat | grep -c Traceback)"
  log "##### ARM $arm done"
done
