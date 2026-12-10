set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
echo "== keep attempt 1 (stock half + probes) $(date -u +%FT%TZ)"
mkdir -p "$OUT/qube-attempt1"
"$BR/bin/d0" "qvm-run -p --no-gui -u root perf2bm-gui-1 'tar -C /tmp/perf2bm/run -cf - .'" | tar -C "$OUT/qube-attempt1" -xf -
find "$OUT/qube-attempt1" -type f | sort
"$BR/bin/d0" 'mv /tmp/perf2bm-d0/out/wincheck /tmp/perf2bm-d0/out/wincheck-attempt1 && ls /tmp/perf2bm-d0/out; . /tmp/perf2bm-d0/lib.sh; x_session; xrun xdotool search --name perf2bm-dom0 || echo "no perf2bm-dom0 test windows left in dom0"'
mv "$OUT/wincheck.txt" "$OUT/wincheck-attempt1.txt"
echo "== kit fix"
bash "$BR/apply-kit-fix.sh"
echo "== push (fixed qube scripts into the qube) $(date -u +%FT%TZ)"
cd "$G/kit"
"$BR/kit.sh" push
echo "== wincheck, both drivers $(date -u +%FT%TZ)"
"$BR/kit.sh" wincheck
echo "== done $(date -u +%FT%TZ)"
