#!/bin/bash
# perf2bm scenario 3b rerun (AWS): fetch one series (phase log and run directories) from dom0 and analyse it.
# Usage: s3br-fetch.sh SERIES
set -u
R=<lab-run>/qmemman; RR=$R/s3b-rerun
cd "$RR" || exit 1
L=$1
$R/bin/d0 "cat /root/perf2bm-s3br/runs/phaseS3br-$L.log" < /dev/null > runs/phaseS3br-$L.log
N=$(grep -o "end s3br$L-[0-9]*-[a-z]*" runs/phaseS3br-$L.log | cut -d' ' -f2 | tr '\n' ' ')
echo "runs: $N"
grep -h "ARM_FAILED" runs/phaseS3br-$L.log && echo "WARNING: an arm failed to start"
bash ana/fetch.sh $N | tee -a runs/FETCH-LOG.txt
python3 ana/s3an.py runs $N > runs/s3an-$L.txt; grep "^==" runs/s3an-$L.txt
python3 ana/s3rban.py --out runs/ana runs - $N > runs/s3rban-$L.txt; sed -n '/^== start states/,$p' runs/s3rban-$L.txt
python3 ana/s3contam.py runs $N > runs/s3contam-$L.txt; cat runs/s3contam-$L.txt
