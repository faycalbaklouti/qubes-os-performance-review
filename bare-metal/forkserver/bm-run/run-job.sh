#!/bin/bash
# forkserver lane: one-command kit run (run-all.sh = preflight, setup, measure, collect), detached on AWS.
echo $$ > ./bm-run/run-job.pid
cd <lab-run>/forkserver
export RUN_ID=$1
echo "start $(date -u +%FT%TZ) RUN_ID=$RUN_ID"
kit/run-all.sh
rc=$?
echo "end $(date -u +%FT%TZ) rc=$rc"
echo "$rc" > ./bm-run/run-all.rc
