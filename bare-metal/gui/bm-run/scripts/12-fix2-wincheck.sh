set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
echo "== kit fix 2: window-check terminal 80x24 (100x30 was maximized by xfwm4 on the 1024x768 screen)"
bash "$BR/apply-kit-fix2.sh" > /dev/null
echo "== kit fix 3: analyze.py reads the whole colour list of small dom0 windows"
python3 - << 'PYEOF'
import hashlib, os, shutil, sys
G = "<lab-run>/gui"
path, orig = G + "/kit/analyze.py", G + "/bm-run/kit-orig/analyze.py"
old = "            hist = re.search(r'colours:(\\S+)', m[7])\n"
new = ("            # the colour list is the last field and has spaces (\"ff0000 x242,ffc1c1 x242\")\n"
       "            hist = re.search(r'colours:(.+)', m[7])\n")
text = open(path).read()
if text.count(old) != 1:
    sys.exit("ABORT: analyze.py: expected 1 match, found %d" % text.count(old))
if not os.path.exists(orig):
    shutil.copy2(path, orig)
before = hashlib.sha256(text.encode()).hexdigest()
text = text.replace(old, new)
open(path, "w").write(text)
print("EDITED analyze.py sha256 %s -> %s" % (before, hashlib.sha256(text.encode()).hexdigest()))
PYEOF
cd "$G"
python3 -m py_compile kit/analyze.py && echo "py_compile OK kit/analyze.py"
{ for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh qube/clients.sh analyze.py; do diff -u "bm-run/kit-orig/$f" "kit/$f" --label "a/kit/$f" --label "b/kit/$f" || true; done; } > bm-run/KIT-CHANGES.diff
sed -n '/kit\/qube\/clients.sh/,$p' bm-run/KIT-CHANGES.diff
echo "== kit's synthetic analysis test with the fixed analyze.py (separate output dir)"
S=$BR/synthetic-recheck; rm -rf "$S"; mkdir -p "$S"
python3 dryrun/synthetic/make_synthetic.py "$S" > /dev/null && python3 dryrun/synthetic/check_synthetic.py "$S" 2>&1 | tail -3
echo "== the fixed analyze.py on run 2's window check (dom0/wincheck as collected after the A/B run)"
python3 kit/analyze.py "$OUT" | sed -n '/## Functional check/,/## Restore/p' | grep -E 'Verdict|tray|override|terminal'
echo "== keep run 2's window check and the A/B run's restore output"
"$BR/bin/d0" 'mv /tmp/perf2bm-d0/out/wincheck /tmp/perf2bm-d0/out/wincheck-run2 && ls /tmp/perf2bm-d0/out'
mv "$OUT/wincheck.txt" "$OUT/wincheck-run2.txt"
mv "$OUT/restore.txt" "$OUT/restore-after-ab.txt"
mv "$OUT/dom0/wincheck" "$OUT/dom0/wincheck-run2"
echo "== push, wincheck, restore, collect, analyze $(date -u +%FT%TZ)"
cd "$G/kit"
"$BR/kit.sh" push wincheck restore collect analyze > "$BR/run3-console.log" 2>&1
echo "kit rc=$? $(date -u +%FT%TZ)"
grep -E '^(WINCHECK|SWAP|DRIVER|RESIZE|VISIBLE|granted|Xorg log|agent|RESTORED|NOT-RESTORED|collected|ERROR)' "$BR/run3-console.log"
grep -E '^0x' "$BR/run3-console.log" | grep -E ' (22x22|240x140|80[0-9]x|79[0-9]x|1024x713)'
sed -n '/## Functional check/,$p' "$OUT/RESULTS.md"
