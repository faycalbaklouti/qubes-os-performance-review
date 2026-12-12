#!/bin/bash
# win-check.sh <start_iso> <end_iso> : host-sampler lines from the last one before start through end.
# FOREIGN = a dom0-exec process line in that range whose args lack this lane's marker "perf2b2-coreadmin-lab".
# QEMU = the lab VM pid sets seen (a change means the lab VM restarted).
ulimit -v 8000000
awk -v s="$1" -v e="$2" '
$2 ~ /^SAMPLER-RESTART/ {next}
{ t=$1; if (t < s) { last=$0; next } if (t > e) exit; if (last != "") { L[++n]=last; last="" } L[++n]=$0 }
END { if (last != "") L[++n]=last
  for (i=1;i<=n;i++) { print "SAMPLE " L[i]; l=L[i]; sub(/.*dom0exec=\[/, "", l); sub(/\]$/, "", l)
    m=split(l, p, "|"); for (j=1;j<=m;j++) if (p[j] ~ /^[0-9]+ / && p[j] ~ /dom0-exec/ && p[j] !~ /perf2b2-coreadmin-lab/) { print "FOREIGN " p[j]; f++ }
    q=L[i]; sub(/ dom0exec=.*/, "", q); sub(/^[^ ]+ /, "", q); Q[q]=1 }
  for (k in Q) print "QEMU " k; print "FOREIGN_COUNT " f+0 }' /srv/qubes-lab/runs/perf2-batch2-20261209/lanes/coreadmin/lab/host/host-sampler.txt
