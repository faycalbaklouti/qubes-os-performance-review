#!/bin/bash
# core-admin-client#540 end to end: python3-qubesadmin + qubes-core-admin-client RPMs of main 9bd168a0 (before)
# and of PR head acd747bd (after), installed in turn in dom0 together with qubes-core-dom0 of main e27c86b6
# (python3-qubesadmin 4.4.3 declares "Conflicts: qubes-core-dom0 < 4.4.1"; --nodeps only skips its
# "qubes-core-qrexec >= 4.4.2" requirement, dom0 has 4.3.15). Real `qvm-template install` (no --skip-start)
# of the debian-13-xfce template RPM, then the template is started. A PATH shim logs every rpm2archive and tar
# call with its CPU time. Run inside flock /root/e2e/LOCK.
set -u
cd /root/e2e/PX2; source ./lib.sh
RPM=$W/d13x.rpm; N=e2e-px2-d13x; SH=$W/shim; mkdir -p $SH
for b in rpm2archive tar; do
  printf '#!/bin/sh\nexec /usr/bin/time -a -o %s/calls.log -f "%s user=%%U sys=%%S wall=%%e exit=%%x | %%C" /usr/bin/%s "$@"\n' $SH $b $b > $SH/$b
  chmod 755 $SH/$b
done
log "=== core-admin-client#540 e2e; lock held by pid $$"; versions
log "template rpm: $(stat -c %s $RPM) bytes, sha256 $(sha256sum < $RPM | cut -c1-64); $(rpm -K $RPM | cut -d: -f2-)"
restore(){
  log "--- restore stock packages (trap)"
  qvm-check -q $N 2>/dev/null && { qvm-shutdown --wait $N 2>/dev/null; qvm-remove -f $N; }
  rpmi --nodeps $ST/python3-qubesadmin-4.3.36-1.fc41.noarch.rpm $ST/qubes-core-admin-client-4.3.36-1.fc41.noarch.rpm $ST/qubes-core-dom0-4.3.53-1.fc41.noarch.rpm
  restart_qubesd
  if rpm -V qubes-core-dom0 python3-qubesadmin qubes-core-admin-client | grep -v ' /var/run/qubes$'; then log "rpm -V: DIFFERENCES above"; else log "rpm -V qubes-core-dom0 python3-qubesadmin qubes-core-admin-client: clean (only the pre-existing /var/run/qubes mode note)"; fi
  log "dependency check (rpm -U --test --replacepkgs of the stock packages, no --nodeps): $(rpm -U --test --replacepkgs $ST/python3-qubesadmin-4.3.36-1.fc41.noarch.rpm $ST/qubes-core-admin-client-4.3.36-1.fc41.noarch.rpm $ST/qubes-core-dom0-4.3.53-1.fc41.noarch.rpm 2>&1 | tr '\n' ' ')(empty = no dependency problems)"
  versions
}
trap restore EXIT
rpmi --nodeps $R/px2base1007/qubes-core-dom0-*.noarch.rpm $R/px2base540/python3-qubesadmin-*.noarch.rpm $R/px2base540/qubes-core-admin-client-*.noarch.rpm
restart_qubesd
for arm in before after; do
  [ $arm = before ] && T=px2base540 || T=px2pr540
  log "##### ARM $arm: $T ($(cat $R/$T/SOURCE_COMMIT))"
  [ $arm = after ] && rpmi --nodeps $R/$T/python3-qubesadmin-*.noarch.rpm $R/$T/qubes-core-admin-client-*.noarch.rpm
  log "[$arm] now: $(rpm -q qubes-core-dom0 python3-qubesadmin qubes-core-admin-client | tr '\n' ' ')"
  rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' python3-qubesadmin | grep -E 'tools/qvm_template(_postprocess)?.py$' | sed 's/^/      /'
  : > $SH/calls.log
  S=$(date +%s.%N)
  PATH=$SH:$PATH /usr/bin/time -o $W/time540 -f "%e s wall; qvm-template and children: %U s user + %S s sys" qvm-template install --name $N $RPM > $W/out540 2>&1; rc=$?
  E=$(date +%s.%N)
  sed 's/\r/\n/g' $W/out540 | grep -v '^\s*$' | tail -4 | sed 's/^/      /'
  log "[$arm] qvm-template install exit=$rc; $(cat $W/time540)"
  log "[$arm] rpm2archive and tar calls (PATH shim, CPU per process):"
  sed 's/^/      /' $SH/calls.log
  log "[$arm] CPU of rpm2archive + tar: $(awk -F'[ =]' '/^(rpm2archive|tar) /{for(i=1;i<=NF;i++){if($i=="user")u+=$(i+1);if($i=="sys")s+=$(i+1)}} END{printf "%.1f s (user %.1f + sys %.1f)", u+s, u, s}' $SH/calls.log)"
  log "[$arm] template: $(qvm-ls --raw-data --fields name,class,state,template $N 2>&1); features qrexec=$(qvm-features $N qrexec 2>&1)"
  V=$(qvm-volume info $N:root vid 2>/dev/null)
  log "[$arm] root volume $V: sha256 $(dd if=/dev/$V bs=4M status=none | sha256sum | cut -c1-64)"
  S=$(date +%s.%N)
  out=$(timeout 300 qvm-run -p $N 'echo "$(hostname) debian $(cat /etc/debian_version)"' 2>&1); rc=$?
  log "[$arm] start + qvm-run: rc=$rc '$out' ($(awk "BEGIN{printf \"%.1f\", $(date +%s.%N)-$S}") s)"
  qvm-shutdown --wait $N; log "[$arm] shutdown: $(qvm-ls --raw-data --fields state $N)"
  qvm-template remove -y $N > $W/out540 2>&1; rc=$?
  log "[$arm] qvm-template remove exit=$rc; exists now: $(qvm-check $N 2>&1)"
  qvm-check -q $N 2>/dev/null && qvm-remove -f $N
  rm -f $W/out540 $W/time540
  log "##### ARM $arm done"
done
rm -rf $SH
