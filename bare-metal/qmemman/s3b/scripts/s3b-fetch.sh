#!/bin/bash
# perf2bm scenario 3b (AWS): fetch one series (phase log and run directories) from dom0 and analyse it.
# Usage: s3b-fetch.sh SERIES
set -u
R=<lab-run>/qmemman; S=$R/s3b
cd $S
L=$1
$R/bin/d0 "cat /root/perf2bm-s3b/runs/phaseS3b-$L.log" < /dev/null > runs/phaseS3b-$L.log
N=$(grep -o "end s3b$L-[0-9]*-[a-z]*" runs/phaseS3b-$L.log | cut -d' ' -f2 | tr '\n' ' ')
echo "runs: $N"
bash ana/fetch.sh $N | tee -a runs/FETCH-LOG.txt
python3 ana/s3an.py runs $N > runs/s3an-$L.txt; cat runs/s3an-$L.txt
python3 ana/s3ban.py runs $N > runs/s3ban-$L.txt; cat runs/s3ban-$L.txt
python3 ana/s3contam.py runs $N > runs/s3contam-$L.txt; cat runs/s3contam-$L.txt
