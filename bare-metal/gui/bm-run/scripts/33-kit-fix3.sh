set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
NOW=$(date -u +%H:%M)
cd "$G"
[ -e bm-run/kit-orig/dom0/preflight.sh ] || cp -p kit/dom0/preflight.sh bm-run/kit-orig/dom0/preflight.sh
python3 "$BR/scripts/32-preflight-fix.py"
bash -n kit/dom0/preflight.sh && echo "bash -n OK kit/dom0/preflight.sh"
shellcheck -x -e SC1091 kit/dom0/preflight.sh && echo "shellcheck OK kit/dom0/preflight.sh"
sed -n '/^xfconf\|^# xfconf/,/SCREENSAVER xset/p' kit/dom0/preflight.sh
{ for f in qube/swap-driver.sh qube/restore.sh dom0/wincheck.sh qube/clients.sh analyze.py dom0/preflight.sh; do
    diff -u "bm-run/kit-orig/$f" "kit/$f" --label "a/kit/$f" --label "b/kit/$f" || true
  done; } > bm-run/KIT-CHANGES.diff
grep -c '^+++ ' bm-run/KIT-CHANGES.diff
python3 - "$NOW" << 'PYEOF'
import sys
path = "./kit/KIT-HISTORY.md"
now = sys.argv[1]
t = open(path).read()
old_tail = ("After the last change the kit's synthetic test passes (`../bm-run/synthetic-recheck`), and on the bare-metal results\n"
            "`analyze.py` prints \"SPEED-UP NOT CLAIMED\" because the window check is FAIL there.\n")
row = ("| %s | `dom0/preflight.sh` | reports the dom0 screen saver: its processes matched on the full command line (`pgrep -f`), "
       "`xfce4-screensaver-command --query` through the session bus, logind `LockedHint`, `xset q`; also reads xfwm4's "
       "`use_compositing` and `unredirect_overlays` through the session bus | The lane's own check used `pgrep` without `-f`, "
       "which can't match process names Linux cuts to 15 characters (`xfce4-screensav`), so it missed a very likely active "
       "screen saver (found in review); xfconf-query had failed without the session bus. Not yet run on the host. |\n" % now)
new_tail = ("After the analyze.py changes the kit's synthetic test passes (`../bm-run/synthetic-recheck`), and on the bare-metal\n"
            "results `analyze.py` prints \"SPEED-UP NOT CLAIMED\" because the window check is FAIL there. The preflight.sh change\n"
            "passes `bash -n` and shellcheck; it has not run on the host yet.\n")
if t.count(old_tail) != 1:
    sys.exit("ABORT: KIT-HISTORY tail not found once")
t = t.replace(old_tail, "")
t = t.rstrip("\n") + "\n" + row + "\n" + new_tail
open(path, "w").write(t)
print(t)
PYEOF
