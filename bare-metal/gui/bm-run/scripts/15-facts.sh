set -u
OUT=./results/root_perf2bm-dom0
cd "$OUT"
echo "-- private Xorg :1 logs: (EE) lines, unique texts (stock and patched)"
ls qube/private/ | head; ls qube/private/Xorg.1.*.log | wc -l
for v in stock patched; do f=$(ls qube/private/Xorg.1.$v.*.log | head -1); echo "## $f"; grep '(EE)' "$f" | sed 's/^\[ *[0-9.]*\] //' | sort | uniq -c; done
echo "-- qube :0 Xorg log (EE) lines"; sed -n '/### Xorg.0.log/,$p' qube-final-logs.txt | grep '(EE)'
echo "-- gui-agent journal warnings"; sed -n '/### journalctl/,/### Xorg.0.log/p' qube-final-logs.txt | grep -i -E 'error|fail|warn' | sort | uniq -c | sort -rn | head
echo "-- dom0 guid log for the qube"; cat dom0-logs/var/log/qubes/guid.perf2bm-gui-1.log
echo "-- terminal screenshots identical?"; md5sum dom0/wincheck/shots-*/window-0x3e001a[68].png
echo "-- results tree"; find . -maxdepth 2 | sort | head -80; du -sh .
