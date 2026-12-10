set -u
G=<lab-run>/gui
OUT=$G/results/root_perf2bm-dom0
cd "$G"
echo "== claim rule in TEST-PLAN.md"; grep -n -i -E 'claim rule|Speed-up shown|only the mechanism' TEST-PLAN.md
echo "== 6e72 / 0e72 occurrences in lane docs and kit"; grep -rn -E '6e72|0e72' --include='*.md' --include='*.txt' --include='SHA256SUMS' . 2>/dev/null | grep -v '/raw/' | cut -c1-160
echo "== full patched sha256"; cat kit/drivers/4.3.21-1.fc44/SHA256SUMS
echo "== analyze.py headline region"; grep -n -E 'def main|wc = wincheck|headline =|speedup =|churn_only =|if speedup|elif churn_only|NOT SHOWN|regressions =|Functional check' kit/analyze.py
echo "== patch hunk"; ls patch/; grep -n -A6 -B2 'CREATE_PIXMAP_USAGE_BACKING_PIXMAP' patch/*.patch | head -40
echo "== unit test logs"; ls build/out/4.3.21-1.fc44/ | grep -i unit; for f in build/out/4.3.21-1.fc44/unit-test*; do echo "## $f"; tail -5 "$f"; done
echo "== run 3 PNG sha256 (stock vs patched)"; (cd "$OUT/dom0/wincheck" && sha256sum shots-stock/*.png shots-patched/*.png | sort | cut -c1-16,64-)
echo "== run 2 terminal PNGs"; (cd "$OUT/dom0/wincheck-run2" && ls -la shots-stock/ shots-patched/ | grep -E '1[0-9]{5} ' ; sha256sum shots-stock/*.png shots-patched/*.png | sort | cut -c1-16,64-)
echo "== d0visible crop"; grep -n 'get_image' kit/dom0/d0visible.py
echo "== HOST.md deviations"; grep -n -E 'deviations|sys-net|NIC stays|autologin' ../HOST.md
