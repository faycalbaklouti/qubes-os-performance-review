set -euo pipefail
G=<lab-run>/gui
python3 - << 'PYEOF'
import hashlib, os, shutil, sys
G = "<lab-run>/gui"
rel = "qube/clients.sh"
path = G + "/kit/" + rel
orig = G + "/bm-run/kit-orig/" + rel
old = "        as_user_bg :0 \"$C/term.log\" xfce4-terminal --disable-server -T perf2bm-wc-term --geometry 100x30 \\\n"
new = ("        # 80x24 fits a 1024x768 dom0 screen: at 100x30 xfwm4 maximized the window and the dom0 resize had no effect\n"
       "        as_user_bg :0 \"$C/term.log\" xfce4-terminal --disable-server -T perf2bm-wc-term --geometry 80x24 \\\n")
text = open(path).read()
if text.count(old) != 1:
    sys.exit("ABORT: %s: expected 1 match, found %d" % (rel, text.count(old)))
os.makedirs(os.path.dirname(orig), exist_ok=True)
if not os.path.exists(orig):
    shutil.copy2(path, orig)
before = hashlib.sha256(text.encode()).hexdigest()
text = text.replace(old, new)
open(path, "w").write(text)
print("EDITED %s sha256 %s -> %s" % (rel, before, hashlib.sha256(text.encode()).hexdigest()))
PYEOF
cd "$G"
bash -n kit/qube/clients.sh && echo "bash -n OK kit/qube/clients.sh"
{ for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh qube/clients.sh; do diff -u "bm-run/kit-orig/$f" "kit/$f" --label "a/kit/$f" --label "b/kit/$f" || true; done; } > bm-run/KIT-CHANGES.diff
sed -n '/clients.sh/,$p' bm-run/KIT-CHANGES.diff
