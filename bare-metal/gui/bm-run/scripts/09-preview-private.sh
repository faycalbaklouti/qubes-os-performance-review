set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
T=$BR/preview-private
rm -rf "$T"; mkdir -p "$T"
cp "$OUT/ab-private.follow.log" "$T/ab-private.log"
python3 "$G/kit/analyze.py" "$T" > "$T/RESULTS.md"
sed -n '/## Run validity/,/## A\/B table/p' "$T/RESULTS.md"
python3 "$BR/mktables.py" "$T" | sed -n '/### Lab method/,/<details>/p'
grep -c '^WINDOW ' "$T/ab-private.log"; grep -c 'WINDOW-FAILED' "$T/ab-private.log" || true
