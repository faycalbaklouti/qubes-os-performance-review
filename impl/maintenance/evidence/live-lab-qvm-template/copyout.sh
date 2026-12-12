#!/bin/bash
# copyout.sh: copies /tmp/perf2b2-ac/*.log and *.done out of dom0 (tar.gz + base64 over hvc1), checks sha256 on both ends,
# and unpacks them under lab/dom0-logs/.
ulimit -v 8000000
L=/srv/qubes-lab/runs/perf2-batch2-20261209/lanes/adminclient/lab
out=$("$L/d0.sh" copyout-logs 120 <<'EOF'
cd /tmp/perf2b2-ac && tar -czf /tmp/perf2b2-ac-logs.tgz *.log *.done qube-logs && sha256sum /tmp/perf2b2-ac-logs.tgz | cut -d' ' -f1 && base64 -w 76 /tmp/perf2b2-ac-logs.tgz && command rm -f /tmp/perf2b2-ac-logs.tgz
EOF
); rc=$?
echo "d0 rc=$rc"
body=$(printf '%s\n' "$out" | sed -n '/^### output:$/,/^### rc=/p' | sed '1d;$d')
want=$(printf '%s\n' "$body" | sed -n 1p)
mkdir -p "$L/dom0-logs"
printf '%s\n' "$body" | sed 1d | grep -v '^$' | base64 -d > "$L/dom0-logs.tgz"
got=$(sha256sum "$L/dom0-logs.tgz" | cut -d' ' -f1)
echo "dom0 sha256=$want host sha256=$got"
[ -n "$want" ] && [ "$want" = "$got" ] && tar -xzf "$L/dom0-logs.tgz" -C "$L/dom0-logs" && echo COPYOUT_OK && ls -la "$L/dom0-logs"
