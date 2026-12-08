#!/bin/bash
# usage: pylint_cmp.sh <upstream-tree> <patched-tree> <rcfile-relative> <files...>
# Prints pylint messages that are new in the patched tree (line numbers ignored).
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208/impl/dom0-desktop
UP=$1; PA=$2; RC=$3; shift 3
run() {
    local tree=$1; shift
    (cd "$tree" && PYTHONPATH="$tree:$R/qubes-core-admin-client:$R/../../src/qubes-core-qrexec:$R/pydeps" \
        timeout 600 xvfb-run -a "$R/venv/bin/python" -m pylint --rcfile="$RC" \
        --reports=n --score=n --msg-template='{path}: {msg_id} {symbol} {obj}: {msg}' "$@" 2>/dev/null \
        | grep -v '^\*\*\*' | sort)
}
run "$UP" "$@" > /tmp/pylint-up.$$ || true
run "$PA" "$@" > /tmp/pylint-pa.$$ || true
echo "upstream messages: $(wc -l < /tmp/pylint-up.$$)  patched messages: $(wc -l < /tmp/pylint-pa.$$)"
echo "--- new in patched:"
comm -13 /tmp/pylint-up.$$ /tmp/pylint-pa.$$
echo "--- gone in patched:"
comm -23 /tmp/pylint-up.$$ /tmp/pylint-pa.$$
rm -f /tmp/pylint-up.$$ /tmp/pylint-pa.$$
