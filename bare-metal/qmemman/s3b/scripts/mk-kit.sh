set -eu
R=<lab-run>/qmemman; S=$R/s3b
mkdir -p $S/kit $S/ana $S/runs $S/raw
cd $R/kit2
date -u +%FT%TZ > $S/kit2-source-sha256.txt
sha256sum lib.sh arm.sh scen.sh rec2.py qsamp.py churn.py hold.py collect-guest.sh availcmp.py phaseS3.sh grow3g.py fetch.sh s3an.py s3contam.py >> $S/kit2-source-sha256.txt
cp lib.sh arm.sh scen.sh rec2.py qsamp.py churn.py hold.py collect-guest.sh availcmp.py $S/kit/
cp s3an.py s3contam.py $S/ana/
cd $S/kit
sed -i 's#/root/perf2bm-qm#/root/perf2bm-s3b#g' lib.sh arm.sh scen.sh collect-guest.sh
grep -n "perf2bm-qm\b\|/root/perf2bm" lib.sh arm.sh scen.sh collect-guest.sh phaseS3b.sh act_s3b.py act-s3b.sh setup-s3b.sh | grep -v "perf2bm-qm-" || true
chmod 755 *.sh act_s3b.py
sha256sum $(ls | grep -v SHA256SUMS) > SHA256SUMS
cat SHA256SUMS
chmod 755 $S/ana/fetch.sh
ls -la $S $S/kit $S/ana
