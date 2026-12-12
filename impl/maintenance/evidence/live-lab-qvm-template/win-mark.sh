#!/bin/bash
# win-mark.sh <label>: contamination record: host pgrep (before any call of mine), then dom0 'qvm-ls --running' via d0.sh.
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab
f=$L/host/$1-pgrep.txt
{ echo "### host_utc=$(date -u +%FT%T.%3NZ)"; pgrep -af "dom0-exec|qemu-system-x86_64 -name qubes" | cut -c1-400; } > "$f"
cat "$f"
"$L/d0.sh" "$1-qvmls" 90 <<'EOF'
date -u +%FT%T.%3NZ; qvm-ls --running 2>/dev/null | cat
EOF
