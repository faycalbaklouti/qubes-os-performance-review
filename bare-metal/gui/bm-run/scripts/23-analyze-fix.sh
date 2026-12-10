set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
NOW=$(date -u +%H:%M)
cd "$G"
echo "== unit-test case table (name, hint, w, h, depth, expected grant)"
sed -n '590,600p' patch/gui-0001-dummyqbs-grant-share-only-window-backing-pixmaps.patch
echo "== analyze.py: window-check gate in the claim rule"
python3 "$BR/scripts/22-analyze-gate.py"
python3 -c 'import ast; ast.parse(open("kit/analyze.py").read()); print("parse OK kit/analyze.py")'
echo "== kit synthetic test with the changed analyze.py"
S=$BR/synthetic-recheck
rm -rf "$S"
mkdir -p "$S"
python3 dryrun/synthetic/make_synthetic.py "$S" > /dev/null
python3 dryrun/synthetic/check_synthetic.py "$S" 2>&1 | tail -4
echo "== analyze the bare-metal results again"
python3 kit/analyze.py "$OUT" > "$OUT/RESULTS.md"
sed -n '/## Headline/,/Possible regressions/p' "$OUT/RESULTS.md"
grep -c 'SPEED-UP SHOWN' "$OUT/RESULTS.md" || true
echo "== diff against the pre-run kit"
{ for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh qube/clients.sh analyze.py; do
    diff -u "bm-run/kit-orig/$f" "kit/$f" --label "a/kit/$f" --label "b/kit/$f" || true
  done; } > bm-run/KIT-CHANGES.diff
sed -n '/a\/kit\/analyze.py/,$p' bm-run/KIT-CHANGES.diff
echo "== kit history note"
cat > kit/KIT-HISTORY.md << 'EOF'
# Kit history

Changes to the kit after it was built and dry-run. The originals are in `../bm-run/kit-orig/`, the full diff is
`../bm-run/KIT-CHANGES.diff`, and `../RESULTS.md` ("Kit changes made during the run") gives the evidence for each.

| UTC, 2026-12-10 | File | Change | Why |
|---|---|---|---|
| 13:53 | `qube/swap-driver.sh`, `qube/restore.sh` | `umount -l` | On real Qubes the running Xorg keeps the bind-mounted driver busy, so a plain `umount` failed at the second swap. |
| 13:53 | `dom0/wincheck.sh` | also writes `d0visible.py`'s `VISIBLE` line for the dom0-resized terminal | `analyze.py` judges that row from that line, which was never written. |
| 14:59 | `qube/clients.sh` | window-check terminal 80x24 | At 100x30 xfwm4 maximized it on a 1024x768 screen, so the dom0 resize did nothing. |
| 14:59 | `analyze.py` | `colours:(.+)` | `d0check.py` writes the colour list with spaces, so a two-colour tray icon read as one colour. |
| NOW_UTC | `analyze.py` | "SPEED-UP SHOWN" now also needs a passing window check; otherwise it prints "SPEED-UP NOT CLAIMED" with the reason | `TEST-PLAN.md`'s claim rule has five gates and the code checked four (found in review). |

After the last change the kit's synthetic test passes (`../bm-run/synthetic-recheck`), and on the bare-metal results
`analyze.py` prints "SPEED-UP NOT CLAIMED" because the window check is FAIL there.
EOF
sed -i "s/NOW_UTC/$NOW/" kit/KIT-HISTORY.md
cat kit/KIT-HISTORY.md
ls -la kit
