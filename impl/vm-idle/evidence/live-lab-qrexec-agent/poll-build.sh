#!/bin/bash
# poll-build.sh : every 30 s, one short locked dom0 call that reads the in-qube build state; exits on OK/FAILED.
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/qrexec/lab
out=$L/raw/build-poll-summary.txt
end=$(( $(date +%s) + 2700 ))
while [ "$(date +%s)" -lt "$end" ]; do
  res=$(printf '%s\n' '# perf2b2-agentidle build-poll' "timeout 40 qvm-run --pass-io --no-color-output --no-color-stderr -u root perf2b2-agentidle 'tail -2 /root/build.log; if grep -q ^BUILD_OK /root/build.log; then echo STATE=OK; elif pgrep -f \"bash /root/[b]uild.sh\" >/dev/null; then echo STATE=RUNNING; else echo STATE=FAILED; fi' </dev/null" | $L/d0.sh build-poll 90 | sed -n '/^### output:/,/^### rc=/p')
  st=$(printf '%s\n' "$res" | grep -o 'STATE=[A-Z]*' | tail -1)
  last=$(printf '%s\n' "$res" | sed -n '2p' | cut -c1-150)
  echo "$(date -u +%T) ${st:-STATE=NONE} | $last" | tee -a "$out"
  case "$st" in STATE=OK) echo BUILD_DONE_OK; exit 0;; STATE=FAILED) echo BUILD_DONE_FAILED; exit 1;; esac
  sleep 30
done
echo BUILD_POLL_TIMEOUT
