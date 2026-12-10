set -euo pipefail
G=<lab-run>/gui
BR=$G/bm-run
OUT=$G/results/root_perf2bm-dom0
echo "== final qube logs before destroy $(date -u +%FT%TZ)"
"$BR/bin/d0" "qvm-run -p --no-gui -u root perf2bm-gui-1 'echo \"### journalctl -b -u qubes-gui-agent\"; journalctl -b -u qubes-gui-agent --no-pager; echo \"### Xorg.0.log\"; cat /home/user/.local/share/xorg/Xorg.0.log'" > "$OUT/qube-final-logs.txt"
wc -l "$OUT/qube-final-logs.txt"
grep -c -E '\(EE\)' "$OUT/qube-final-logs.txt" || true
grep -E 'Failed to get window dump|can.t dump|Failed to allocate' "$OUT/qube-final-logs.txt" | head -5 || true
echo "== destroy $(date -u +%FT%TZ)"
cd "$G/kit"
"$BR/kit.sh" destroy
echo "== copy the removed qube's dom0 logs"
mkdir -p "$OUT/dom0-logs"
"$BR/bin/d0" 'tar -C / -cf - $(cd / && ls -d var/log/qubes/*perf2bm-gui-1* var/log/xen/console/guest-perf2bm-gui-1* var/log/libvirt/libxl/perf2bm-gui-1* 2>/dev/null)' | tar -C "$OUT/dom0-logs" -xf -
find "$OUT/dom0-logs" -type f | sort
