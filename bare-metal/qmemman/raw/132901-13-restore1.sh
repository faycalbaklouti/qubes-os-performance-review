set -u
Q=/root/perf2bm-qm
echo "== stop test units, start stock qubes-qmemman"
$Q/bin/arm.sh restore
$Q/bin/arm.sh failsafe-off
qvm-features --unset default-dvm preload-dispvm-max 2>/dev/null; echo "default-dvm features:"; qvm-features default-dvm
qs=$(for q in $(qvm-ls --raw-list | grep '^perf2bm-qm-'); do [ "$(qvm-features $q perf2bm-throwaway 2>/dev/null)" = 1 ] && echo $q; done | tr '\n' ' ')
echo "throwaway qubes: $qs"
timeout 300 qvm-shutdown --wait --timeout 240 $qs; echo "shutdown rc=$?"
for q in $qs; do timeout 120 qvm-remove -f $q; echo "remove $q rc=$?"; done
qvm-ls --running --raw-list | sort | tr '\n' ' '; echo
