set -u
RUN=<lab-run>
G=$RUN/gui
OUT=$G/results/root_perf2bm-dom0
echo "== qmemman ps list: session processes at 12:16"
f=$RUN/qmemman/runs/s2w3-stock/post-ps.txt; ls -la "$f"; sed -n '1p;180,192p' "$f" | cut -c1-150
echo "== all full-screen grabs"
(cd "$OUT/dom0" && sha256sum wincheck-attempt1/shots-stock/screen.png wincheck-run2/shots-*/screen.png wincheck/shots-*/screen.png | cut -c1-16,64-)
echo "== xfwm4 4.18.0 compositor.c map_win (upstream)"
W=$G/bm-run/xfwm4-src; mkdir -p "$W"
[ -s "$W/compositor.c" ] || curl -fsSL --max-time 60 -o "$W/compositor.c" "https://gitlab.xfce.org/xfce/xfwm4/-/raw/xfwm4-4.18.0/src/compositor.c" || echo "fetch failed"
ls -la "$W/compositor.c"; sha256sum "$W/compositor.c" | cut -c1-16
awk '/^map_win \(CWindow \*cw\)/,/^}/' "$W/compositor.c" | head -80
echo "== nested lab numbers"
grep -n -E '41 ?%|88 ?%|31 MB|Xorg CPU|usr=|sys=' <lab-run-0>/notes/impl-gui.md | head -20
echo "== PR branch: test Makefile and vmside.c on main vs v4.3.21"
ls $G/gui-pr 2>/dev/null | head; ls $RUN/gui-pr/out 2>/dev/null | head
P=$RUN/gui-pr/src
git -C "$P" log --oneline -3 2>&1 | head -3
git -C "$P" tag -l 'v4.3.2*' 2>&1 | head -5
git -C "$P" diff --stat v4.3.21 HEAD~1 -- xf86-video-dummy/src xf86-qubes-common xf86-input-mfndev gui-agent/vmside.c 2>&1 | tail -6
grep -n -E 'unused-but-set|CFLAGS' $RUN/gui-pr/out/*.patch 2>/dev/null | head -6
