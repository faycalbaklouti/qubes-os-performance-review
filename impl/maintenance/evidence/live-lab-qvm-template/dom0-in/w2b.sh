#!/bin/bash
# perf2b2-ac ADDITIONAL observation after W2 (not part of the request; the request's start+print line failed with qvm-run rc 125):
# shut the throwaway template down (kill if the shutdown fails), set the qrexec feature, then re-run the request's start+print line.
N=perf2b2-ac-d13min
echo "== W2b start $(date -u +%FT%TZ) as $(id -un)"
qvm-ls $N | cat
echo "== features before"; qvm-features $N; echo "features rc=$?"
echo "== shutdown"; qvm-shutdown --wait --timeout 300 $N; echo "shutdown rc=$?"
if qvm-check --quiet --running $N; then echo "still running, qvm-kill"; qvm-kill $N; echo "kill rc=$?"; fi
qvm-ls $N | cat
echo "== qvm-features $N qrexec 1"; qvm-features $N qrexec 1; echo "features rc=$?"
echo "== request's start+print line, same qube"
qvm-start $N && qvm-run -p $N 'cat /etc/debian_version'; echo "start+run rc=$?"; qvm-shutdown --wait $N; echo "shutdown rc=$?"
qvm-ls $N | cat
echo "== W2b end $(date -u +%FT%TZ)"
