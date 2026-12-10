#!/bin/bash
# Dry run of guid-ab.sh's local path: help text, option checks, the binaries check through bins/DEFAULT and the
# analyze command on the synthetic results that synth.py left in /tmp/synth (no ssh involved).
set -uo pipefail
dry() {
    echo "DRY $1 $2: ${*:3}"
}
K=/g/kit
out=$(bash "$K/guid-ab.sh" --help 2>&1)
if grep -q '^usage: guid-ab.sh \[options\] COMMAND' <<< "$out" && grep -q 'cleanup' <<< "$out"; then r=PASS; else r=FAIL; fi
dry "$r" "guid-ab.sh --help prints the usage from its header" "$(head -1 <<< "$out")"
out=$(bash "$K/guid-ab.sh" --order XY analyze 2>&1)
rc=$?
if [ "$rc" = 1 ] && grep -q 'order must be alt, AB or BA' <<< "$out"; then r=PASS; else r=FAIL; fi
dry "$r" "guid-ab.sh rejects a bad --order before doing anything" "rc=$rc $out"
out=$(bash "$K/guid-ab.sh" -q not-a-kit-qube analyze 2>&1)
rc=$?
if [ "$rc" = 1 ] && grep -q 'must start with perf2bm-' <<< "$out"; then r=PASS; else r=FAIL; fi
dry "$r" "guid-ab.sh refuses a qube name outside perf2bm-*" "rc=$rc $out"
out=$(bash "$K/guid-ab.sh" -o /tmp/synth/separated analyze 2>&1)
rc=$?
if [ "$rc" = 0 ] && grep -q 'wrote /tmp/synth/separated/RESULTS-draft.md' <<< "$out" && grep -q '^CLAIM: with the patch' /tmp/synth/separated/RESULTS-draft.md; then r=PASS; else r=FAIL; fi
dry "$r" "guid-ab.sh finds bins/$(cat "$K/bins/DEFAULT"), checks their sha256 and runs analyze" "rc=$rc $(tail -2 <<< "$out" | tr '\n' ' ')"
