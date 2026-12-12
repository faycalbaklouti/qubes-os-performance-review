#!/bin/bash
# core-admin#1007 end to end: qubes-core-dom0 RPM of main e27c86b6 (before) and of PR head 5ba01b24 (after),
# installed in turn in dom0; qubesd restarted; tar stream of a qube's private volume, qvm-backup,
# qvm-backup-restore --verify-only, full restore and volume comparison. Run inside flock /root/e2e/LOCK.
set -u
cd /root/e2e/PX2; source ./lib.sh
Q=e2e-px2-a; D=$W/bk1007; mkdir -p $D; echo "e2e-px2-pass" > $D/pass
log "=== core-admin#1007 e2e; lock held by pid $$"; versions
log "stock tarwriter: $(rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' qubes-core-dom0 | grep 'qubes/tarwriter.py$')"
restore(){
  log "--- restore stock qubes-core-dom0 (trap)"
  rpmi $ST/qubes-core-dom0-4.3.53-1.fc41.noarch.rpm; restart_qubesd
  if rpm -V qubes-core-dom0 | grep -v ' /var/run/qubes$'; then log "rpm -V qubes-core-dom0: DIFFERENCES above"; else log "rpm -V qubes-core-dom0: clean (only the pre-existing /var/run/qubes mode note)"; fi
  versions
}
trap restore EXIT
qvm-check -q --running $Q && qvm-shutdown --wait $Q
ORIG=$(dd if=/dev/qubes_dom0/vm-$Q-private bs=4M status=none | sha256sum | cut -c1-64)
log "private volume of $Q: sha256 $ORIG (qube halted for the whole run)"
for arm in before after; do
  [ $arm = before ] && T=px2base1007 || T=px2pr1007
  log "##### ARM $arm: $T ($(cat $R/$T/SOURCE_COMMIT))"
  rpmi $R/$T/qubes-core-dom0-*.noarch.rpm; restart_qubesd
  log "[$arm] now: $(rpm -q qubes-core-dom0); installed tarwriter: $(sha256sum $(python3 -c 'import qubes.tarwriter as t; print(t.__file__)'))"
  for i in 1 2; do
    # PID fixed: the GNU sparse member name holds the PID, everything else in the stream is deterministic
    python3 -c 'import os, runpy, sys; os.getpid = lambda: 4242; sys.argv = ["tarwriter", "--override-name=private.img", sys.argv[1]]; runpy.run_module("qubes.tarwriter", run_name="__main__")' /dev/qubes_dom0/vm-$Q-private > $D/stream.tar
    log "[$arm] tarwriter stream $i of vm-$Q-private: $(sha256sum < $D/stream.tar | cut -c1-64) $(stat -c %s $D/stream.tar) bytes; $(tar -tvvf $D/stream.tar | head -1)"
  done
  rm -f $D/stream.tar
  rm -rf $D/bk; mkdir -p $D/bk
  S=$(date +%s.%N)
  qvm-backup -y --passphrase-file $D/pass $D/bk $Q > $D/out 2>&1; rc=$?
  E=$(date +%s.%N); B=$(ls $D/bk/qubes-* | head -1)
  grep -E "^\s*$Q |Total size" $D/out | sed 's/^/      /'
  log "[$arm] qvm-backup rc=$rc in $(awk "BEGIN{printf \"%.1f\", $E-$S}") s: $(stat -c '%s bytes %n' $B)"
  qvm-backup-restore --verify-only --passphrase-file $D/pass $B > $D/out 2>&1; rc=$?
  grep -E "Verifying|Done|rror" $D/out | sed 's/^/      /'; log "[$arm] qvm-backup-restore --verify-only rc=$rc"
  before_list=$(qvm-ls --raw-list)
  qvm-backup-restore -y --rename-conflicting --passphrase-file $D/pass $B $Q > $D/out 2>&1; rc=$?
  NEW=$(comm -13 <(echo "$before_list" | sort) <(qvm-ls --raw-list | sort) | head -1)
  log "[$arm] qvm-backup-restore rc=$rc, restored as '$NEW'"
  if [ -n "$NEW" ]; then
    RS=$(dd if=/dev/qubes_dom0/vm-$NEW-private bs=4M status=none | sha256sum | cut -c1-64)
    log "[$arm] private volume: original $ORIG restored $RS $([ "$ORIG" = "$RS" ] && echo IDENTICAL || echo DIFFERENT)"
    qvm-remove -f $NEW >/dev/null 2>&1; log "[$arm] removed $NEW: $(qvm-check $NEW 2>&1)"
  fi
  rm -rf $D/bk $D/out
  log "##### ARM $arm done"
done
rm -rf $D
