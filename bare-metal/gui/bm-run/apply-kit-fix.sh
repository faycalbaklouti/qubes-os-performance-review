set -euo pipefail
G=<lab-run>/gui
python3 - << 'PYEOF'
import hashlib, os, shutil, sys
G = "<lab-run>/gui"
K = G + "/kit"
ORIG = G + "/bm-run/kit-orig"
edits = [
    ("qube/swap-driver.sh",
     'while mountpoint -q "$DRV"; do umount "$DRV"; done\n',
     '# lazy unmount: the running Xorg :0 still maps the mounted driver (a plain umount fails with "target is busy");\n'
     '# the restart below replaces that Xorg, and loaded-driver.sh then hashes the file the new Xorg really mapped\n'
     'while mountpoint -q "$DRV"; do umount -l "$DRV"; done\n'),
    ("qube/restore.sh",
     'while mountpoint -q "$DRV"; do umount "$DRV"; n=$((n + 1)); done\n',
     '# lazy unmount: Xorg :0 still maps the mounted driver until the restart below (see swap-driver.sh)\n'
     'while mountpoint -q "$DRV"; do umount -l "$DRV"; n=$((n + 1)); done\n'),
    ("dom0/wincheck.sh",
     '    xrun python3 "$D0/d0check.py" "$QUBE" | tee "$OUT/d0check-$VARIANT.txt"\n',
     '    # the VISIBLE line of the dom0-resized terminal is what analyze.py judges for that row\n'
     '    { xrun python3 "$D0/d0check.py" "$QUBE"; xrun python3 "$D0/d0visible.py" "$QUBE" perf2bm-wc-term || true; } |\n'
     '        tee "$OUT/d0check-$VARIANT.txt"\n'),
]
os.makedirs(ORIG + "/qube", exist_ok=True); os.makedirs(ORIG + "/dom0", exist_ok=True)
for rel, old, new in edits:
    path = K + "/" + rel
    text = open(path).read()
    if text.count(old) != 1:
        sys.exit("ABORT: %s: expected 1 match, found %d" % (rel, text.count(old)))
    if not os.path.exists(ORIG + "/" + rel):
        shutil.copy2(path, ORIG + "/" + rel)
    before = hashlib.sha256(text.encode()).hexdigest()
    text = text.replace(old, new)
    open(path, "w").write(text)
    print("EDITED %s sha256 %s -> %s" % (rel, before, hashlib.sha256(text.encode()).hexdigest()))
PYEOF
cd "$G"
for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh; do bash -n "kit/$f" && echo "bash -n OK kit/$f"; done
if command -v shellcheck > /dev/null; then shellcheck -x kit/qube/swap-driver.sh kit/qube/restore.sh kit/dom0/wincheck.sh && echo "shellcheck OK"; else echo "shellcheck not installed"; fi
{ for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh; do diff -u "bm-run/kit-orig/$f" "kit/$f" --label "a/kit/$f" --label "b/kit/$f" || true; done; } > bm-run/KIT-CHANGES.diff
cat bm-run/KIT-CHANGES.diff
