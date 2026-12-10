#!/bin/bash
# perf2bm scenario 3b (AWS): collect the guest sampler logs and the guests' timer journals, fetch them and the dom0
# work directory with sha256 checks, then restore the host and write the receipt. Copy of the lane's
# scripts/s3-end.sh with the s3b paths. Stops before deleting anything in dom0 if a fetch fails.
set -u
R=<lab-run>/qmemman; S=$R/s3b
cd $S
$S/bin/d0run s3b-20-collect-guest < scripts/s3b-collect-guest-d0.sh
out=$(bash ana/fetch.sh guest-s3b); echo "$out" | tee -a runs/FETCH-LOG.txt
echo "$out" | grep -q "guest-s3b sha256=.* OK" || { echo "STOP: guest log fetch failed"; exit 1; }
out=$(bash scripts/s3b-final-fetch.sh); echo "$out" | tee -a runs/FETCH-LOG.txt
echo "$out" | grep -q FINAL_FETCH_OK || { echo "STOP: final fetch failed"; exit 1; }
$S/bin/d0run s3b-21-restore1 < scripts/s3b-restore1-d0.sh
$S/bin/d0run s3b-22-restore2-receipt < scripts/s3b-restore2-d0.sh
$S/bin/d0run s3b-23-freshness < scripts/s3b-freshness-d0.sh
echo "S3B_END_DONE $(date -u +%FT%TZ)"
