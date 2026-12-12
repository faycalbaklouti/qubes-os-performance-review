#!/bin/bash
# perf2b2-ac restore (request's restore step), as the normal user.
N=perf2b2-ac-d13min
echo "== RESTORE start $(date -u +%FT%TZ) as $(id -un)"
if qvm-check $N; then qvm-shutdown --wait $N; echo "shutdown rc=$?"; qvm-template --yes remove $N; echo "remove exit $?"; fi
qvm-check $N; echo "qvm-check rc=$?"
rm -rf /tmp/qvmt-ab /tmp/qvmt-shim /var/tmp/qvmt-dl; echo "rm rc=$?"
ls -ld /tmp/qvmt-ab /tmp/qvmt-shim /var/tmp/qvmt-dl 2>&1
echo "== RESTORE end $(date -u +%FT%TZ)"
