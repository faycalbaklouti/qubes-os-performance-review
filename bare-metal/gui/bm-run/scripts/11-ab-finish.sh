set -u
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
tail -4 "$BR/ab-run.console.log"
echo "== kit RESULTS.md (validity, verdicts, headline)"
sed -n '/## Run validity/,/## A\/B table/p;/## Verdicts/,/## Functional/p' "$OUT/RESULTS.md"
echo "== e2e tables"
python3 "$BR/mktables.py" "$OUT" | sed -n '/### Real GUI/,/### Lab method/p'
