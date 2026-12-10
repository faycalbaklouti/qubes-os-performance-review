#!/bin/bash
# End-to-end dry run of the controller and dom0 scripts against the qmock
# stand-ins (no Xen, no qubesd, no X server). Runs in the dry-run container:
# run-all.sh with ROUNDS=2, then 90-restore.sh --purge, then checks the results.
set -euo pipefail
M=/tmp/mockdom0
rm -rf "$M" /tmp/mock-results
mkdir -p "$M/bin" "$M/state/qubes" "$M/root" "$M/pylib/qubesadmin"
cp /kit/dryrun/mock/* "$M/"
chmod +x "$M/qmock" "$M/fake-ssh" "$M/python3"
for c in qvm-check qvm-clone qvm-create qvm-tags qvm-prefs qvm-features qvm-start qvm-shutdown \
         qvm-kill qvm-remove qvm-ls qvm-volume qvm-run qubes-prefs xl xenpm pgrep dnf; do
    ln -s "$M/qmock" "$M/bin/$c"
done
ln -s "$M/python3" "$M/bin/python3"
touch "$M/pylib/qubesadmin/__init__.py" "$M/pylib/qubesadmin/events.py" "$M/xauth"
src=$M/state/qubes/fedora-44-xfce
mkdir -p "$src/features" "$src/prefs"
echo TemplateVM > "$src/class"
: > "$src/template"
: > "$src/tags"
echo Halted > "$src/state"
echo "Qubes release 4.3.2 (mock dom0)" > /etc/qubes-release
cat > "$M/config.env" <<EOF
DOM0=mock-dom0
SSH_BIN=$M/fake-ssh
REMOTE_DIR=$M/root/perf2fork
RESULTS_DIR=/tmp/mock-results
ROUNDS=2
SETTLE_MIN=0
IDLE_TIMEOUT=10
WINDOW_TIMEOUT=10
PRELOAD_TIMEOUT=20
X_AUTHORITY=$M/xauth
EOF
export MOCK_DIR=$M MOCK_STATE=$M/state MOCK_VERSION_ENV=/kit/build/version.env
export PYTHONPATH=$M/pylib P2F_CONFIG=$M/config.env RUN_ID=mock-e2e

bash /kit/kit/run-all.sh
bash /kit/kit/90-restore.sh --purge

python3 - <<'EOF'
import json, os
recs = [json.loads(l) for l in open('/tmp/mock-results/mock-e2e/runs.jsonl')]
keys = sorted((r['scenario'], r['arm'], r['round']) for r in recs)
want = sorted((s, a, r) for s in ('appvm', 'preload', 'cold') for a in 'ab' for r in (1, 2))
assert keys == want, keys
assert all(r['t_win'] for r in recs), [r for r in recs if not r['t_win']]
assert all(r['dom0'].get('used_preload') for r in recs if r['scenario'] == 'preload')
assert all(r['dom0'].get('refill_s') for r in recs if r['scenario'] == 'preload')
assert all(r['guest']['manifest']['arm'] == r['arm'] for r in recs)
summary = json.load(open('/tmp/mock-results/mock-e2e/summary.json'))
assert summary['records'] == 12 and summary['excluded'] == 0, summary
assert os.path.exists('/tmp/mock-results/mock-e2e/REPORT.md')
print('mock e2e records ok: 12 runs, all windows seen, preloads used and refilled')
EOF
left=$(ls "$M/state/qubes")
[[ $left == fedora-44-xfce ]] || { echo "FAIL: qubes left after restore: $left"; exit 1; }
[[ ! -e $M/root/perf2fork ]] || { echo "FAIL: --purge left $M/root/perf2fork"; exit 1; }
grep -q 'RESTORE: OK' /tmp/mock-results/restore-*.txt || { echo "FAIL: restore did not report OK"; exit 1; }
echo "mock-e2e: all ok"
