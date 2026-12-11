#!/bin/bash
set -u
RR=./s3b-rerun
cd "$RR" || exit 1
S12="s3br1-1-stock s3br1-2-patched s3br1-3-fix s3br1-4-patched s3br1-5-fix s3br1-6-stock s3br2-1-fix s3br2-2-stock s3br2-3-patched s3br2-4-stock s3br2-5-patched s3br2-6-fix"
S34="s3br3-1-stock s3br3-2-patched s3br3-3-fix s3br3-4-patched s3br3-5-fix s3br3-6-stock s3br4-1-fix s3br4-2-stock s3br4-3-patched s3br4-4-stock s3br4-5-patched s3br4-6-fix"
python3 -B ana/s3rban.py --out runs/ana-34 runs - $S34 > runs/s3rban-34.txt 2>&1
python3 -B ana/s3rban.py --out runs/ana-12 runs - $S12 > runs/s3rban-12.txt 2>&1
python3 -B ana/s3rban.py --out runs/ana-1234 runs - $S12 $S34 > runs/s3rban-1234.txt 2>&1
python3 -B ana/s3rban.py --all --out runs/ana-34-all runs - $S34 > runs/s3rban-34-all.txt 2>&1
python3 -B ana/s3contam.py runs s3brD-1-stock s3brD-2-patched s3brD-3-fix $S12 $S34 > runs/s3contam-all.txt 2>&1
echo "######## PRIMARY: series 3 and 4"; sed -n '/^== mode start/,$p' runs/s3rban-34.txt
echo "######## series 1 and 2 (fixed 15 s wait)"; sed -n '/^== mode start/,$p' runs/s3rban-12.txt | grep -E "^== |repeats:|runs,|      (lift|write|grower_below_s|grower_below_max|grower_pswpout)|below use"
echo "######## all four series"; sed -n '/^== mode start/,$p' runs/s3rban-1234.txt | grep -E "repeats:|runs,| vs "
echo "######## series 3 and 4, every repeat counted"; sed -n '/^== mode start/,$p' runs/s3rban-34-all.txt | grep -E "repeats:|runs,| vs "
echo "######## gate waits and swap resets per series"
for s in 1 2 3 4; do
  w=$(grep -h "MARK gate_wait_" runs/s3br$s-*/scen.log 2>/dev/null | sed 's/.*waited_s=\([0-9.]*\).*/\1/' | sort -n | awk '{a[NR]=$1} END {if (NR) printf "n=%d min=%s median=%s max=%s at90=%d", NR, a[1], a[int((NR+1)/2)], a[NR], 0}')
  t=$(grep -h "MARK gate_wait_" runs/s3br$s-*/scen.log 2>/dev/null | grep -c "waited_s=90")
  r=$(grep -h "MARK swapreset_[0-9]" runs/s3br$s-*/scen.log | sed 's/.*swap_used_before_kB=\([0-9]*\) swap_used_after_kB=\([0-9]*\).*reset_s=\([0-9.]*\) reset_rc=\([0-9]*\).*/\1 \2 \3 \4/' | awk '{n++; if ($2 > m2) m2 = $2; if ($1 > m1) m1 = $1; if ($3 > m3) m3 = $3; if ($4 != 0) bad++} END {printf "resets=%d max_before_kB=%d max_after_kB=%d max_s=%s failed=%d", n, m1, m2, m3, bad + 0}')
  echo "series $s: gate wait ${w:-none} (at the 90 s limit: $t); swap reset $r"
done
echo "######## contamination, all runs"; grep -v ": none$" runs/s3contam-all.txt
echo "######## traces"
python3 -B ana/s3btrace.py runs s3br4-3-patched 3 2 > runs/s3btrace-4-3p-r3.txt; grep -v balance_when runs/s3btrace-4-3p-r3.txt | head -24
python3 -B ana/s3btrace.py runs s3br4-6-fix 2 2 > runs/s3btrace-4-6f-r2.txt; grep -v balance_when runs/s3btrace-4-6f-r2.txt | head -16
python3 -B ana/s3btrace.py runs s3br3-1-stock 2 2 > runs/s3btrace-3-1s-r2.txt; grep -v balance_when runs/s3btrace-3-1s-r2.txt | head -16
