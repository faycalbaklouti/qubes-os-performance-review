#!/bin/bash
# perf2b2-ac: remove the stock-installed throwaway template between the windows, as the normal user.
N=perf2b2-ac-d13min
echo "== RM1 start $(date -u +%FT%TZ) as $(id -un)"
qvm-template --yes remove $N; echo "remove exit $?"
qvm-check $N; echo "qvm-check rc=$?"
echo "== RM1 end $(date -u +%FT%TZ)"
