#!/bin/bash
# perf2bm scenario runner (dom0): start the arm daemon, record xenstore/Xen free memory,
# run one action script, save the daemon journal and the whole journal.
# Usage: scen.sh NAME stock|patched|fix CONF ACTION [ARGS...]   (ACTION is a file in bin/)
# Rerun: stops (and restores stock) if the arm does not start; records the overlays' sha256 for each run.
set -u
NAME=$1; KIND=$2; CONF=$3; ACT=$4; shift 4
Q=/root/perf2bm-s3br; D=$Q/runs/$NAME
mkdir -p "$D"
exec > "$D/scen.log" 2>&1
. $Q/bin/lib.sh
START_EPOCH=$(date +%s)
echo "scen start epoch=$START_EPOCH mono=$(mono) name=$NAME kind=$KIND conf=$CONF action=$ACT $*"
qvm-ls --running > "$D/pre-qvm-ls-running.txt" 2>&1; xl list > "$D/pre-xl-list.txt" 2>&1
python3 $Q/bin/rec2.py "$D/rec.txt" "${REC_S:-1}" &
REC=$!
if ! ARM_PROPS="-p LogRateLimitIntervalSec=0" $Q/bin/arm.sh start "$NAME" "$KIND" "$CONF"; then
  echo "ARM_FAILED kind=$KIND"; kill "$REC"; $Q/bin/arm.sh restore; exit 1
fi
echo "overlay sha256: $(cd $Q && sha256sum overlay/qubes/qmemman/systemstate.py overlay-fix/qubes/qmemman/systemstate.py 2>&1 | tr '\n' ' ')"
echo "overlay source: $(cat $Q/overlay/SOURCE 2>&1) | $(cat $Q/overlay-fix/SOURCE 2>&1)"
mark armed
NAME=$NAME D=$D UNIT=perf2bm-qmd-$NAME bash "$Q/bin/$ACT" "$@"
echo "action rc=$?"
mark action_end "cpu: $(p=$(systemctl show -p MainPID --value perf2bm-qmd-$NAME); sed 's/.*) //' /proc/$p/stat | awk '{print "ticks=" $12+$13}') $(systemctl show -p CPUUsageNSec perf2bm-qmd-$NAME)"
kill "$REC"
qvm-ls --running > "$D/post-qvm-ls-running.txt" 2>&1; xl list > "$D/post-xl-list.txt" 2>&1
journalctl -u "perf2bm-qmd-$NAME" -o short-monotonic --no-pager > "$D/journal-unit.txt" 2>&1
journalctl -b -o short-monotonic --no-pager --since "@$START_EPOCH" > "$D/journal-all.txt" 2>&1
echo "scen end mono=$(mono)"
touch "$D/done"
