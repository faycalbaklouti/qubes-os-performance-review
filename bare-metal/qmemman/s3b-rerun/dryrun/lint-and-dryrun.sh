#!/bin/bash
# perf2bm scenario 3b rerun (AWS only, no host): syntax and lint checks of the kit, the AWS-side overlay checks, the
# final fetch's tar excludes, the act mock, and the analysis on the first 3b run's data (read-only; output to dryrun/).
set -u
RR=./s3b-rerun
cd "$RR" || exit 1
SH="kit/*.sh scripts/*.sh bin/d0run ana/fetch.sh dryrun/*.sh"
echo "== bash -n"
for f in $SH; do bash -n "$f" || echo "BASH_N_FAIL $f"; done
echo "bash -n done"
echo "== shellcheck -S warning (warnings and errors)"
# shellcheck disable=SC2086
shellcheck -s bash -S warning $SH; echo "shellcheck warning-level rc=$?"
echo "== shellcheck, all levels: findings per file"
# shellcheck disable=SC2086
shellcheck -s bash -f gcc $SH | cut -d: -f1 | sort | uniq -c
echo "== pyflakes"
.venv/bin/python -m pyflakes kit/*.py ana/*.py; echo "pyflakes rc=$?"
echo "== AST parse (no bytecode written)"
for f in kit/*.py ana/*.py; do python3 -c "import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])" "$f" || echo "PARSE_FAIL $f"; done
echo "ast done"
echo "== kit SHA256SUMS check on AWS"
(cd kit && sha256sum -c --quiet SHA256SUMS && echo "kit sums OK")
echo "== push-overlays.sh --check (AWS-side checks only)"
bash scripts/push-overlays.sh --check
echo "== final fetch tar excludes"
T=$(mktemp -d "$RR/dryrun/tartest.XXXXXX")
mkdir -p "$T/w/overlay/qubes" "$T/w/overlay-fix/qubes" "$T/w/patched-files" "$T/w/patched-fix-files" "$T/w/runs/s3br1-1-stock" "$T/w/bin"
touch "$T/w/overlay/qubes/x" "$T/w/overlay-fix/qubes/x" "$T/w/patched-files/x" "$T/w/patched-fix-files/x" "$T/w/runs/s3br1-1-stock/scen.log" "$T/w/bin/arm.sh" "$T/w/overlay-sums.txt"
(cd "$T/w" && tar -czf "$T/t.tgz" --exclude=./overlay --exclude=./overlay-fix --exclude=./patched-files --exclude=./patched-fix-files . && tar -tzf "$T/t.tgz" | sort | tr '\n' ' '); echo
rm -rf "$T"
echo "== act mock"
bash dryrun/act-mock.sh
