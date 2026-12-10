#!/bin/bash
set -u
R=<lab-run>/qmemman
cd $R
L=$1
$R/bin/d0 "cat /root/perf2bm-qm/runs/phaseS3-$L.log" < /dev/null > runs/phaseS3-$L.log
N=$(grep -o "end s3$L-[0-9]*-[a-z]*" runs/phaseS3-$L.log | cut -d' ' -f2 | tr '\n' ' ')
echo "runs: $N"
bash kit2/fetch.sh $N | tee -a runs/FETCH-LOG-s3.txt
python3 kit2/s3an.py runs $N | tee runs/s3an-$L.txt
