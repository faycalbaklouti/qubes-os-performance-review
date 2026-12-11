#!/bin/bash
# perf2bm scenario 3b rerun (AWS): collect the guest sampler logs and the guests' timer journals, fetch them and the dom0
# work directory with sha256 checks, then restore the host and write the receipt. Copy of the first 3b
# run's s3b-end.sh with the rerun's paths. Stops before deleting anything in dom0 if a fetch fails.
set -u
R=<lab-run>/qmemman; S=$R/s3b-rerun
cd "$S" || exit 1
$S/bin/d0run s3br-20-collect-guest < scripts/s3br-collect-guest-d0.sh
out=$(bash ana/fetch.sh guest-s3br); echo "$out" | tee -a runs/FETCH-LOG.txt
echo "$out" | grep -q "guest-s3br sha256=.* OK" || { echo "STOP: guest log fetch failed"; exit 1; }
out=$(bash scripts/s3br-final-fetch.sh); echo "$out" | tee -a runs/FETCH-LOG.txt
echo "$out" | grep -q FINAL_FETCH_OK || { echo "STOP: final fetch failed"; exit 1; }
$S/bin/d0run s3br-21-restore1 < scripts/s3br-restore1-d0.sh
$S/bin/d0run s3br-22-restore2-receipt < scripts/s3br-restore2-d0.sh
$S/bin/d0run s3br-23-freshness < scripts/s3br-freshness-d0.sh
echo "S3BR_END_DONE $(date -u +%FT%TZ)"
