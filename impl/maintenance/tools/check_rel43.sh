#!/bin/bash
# Apply the exported patches to origin/release4.3 (scratch worktrees, removed
# afterwards) and run the touched tests there.
set -uo pipefail
BASE=/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance
P=/srv/qubes-lab/runs/perf-broad-20261208/patches
PY=$BASE/venv/bin/python
for r in qubes-core-admin-client qubes-core-admin qubes-core-admin-linux qubes-desktop-linux-manager; do
    S=$BASE/scratch-rel43-$r
    rm -rf "$S"
    git -C "$BASE/$r" worktree add -q --detach "$S" origin/release4.3
    echo "== $r: release4.3 $(git -C "$S" rev-parse --short=12 HEAD), main..release4.3 merge-base $(git -C "$BASE/$r" merge-base origin/main origin/release4.3 2>/dev/null | cut -c1-12)"
    if git -C "$S" -c user.name=x -c user.email=x@x am -q --3way $P/$r/*.patch >/dev/null 2>&1; then
        echo "git am: applies cleanly ($(ls $P/$r | wc -l) patch(es))"
    else
        echo "git am: FAILED"; git -C "$S" am --show-current-patch=diff 2>/dev/null | head -5; git -C "$S" status --short | head; git -C "$S" am --abort
    fi
    case $r in
    qubes-core-admin-client)
        (cd "$S" && PYTHONPATH=$S:test-packages $PY -c "import qubesadmin.tools.qvm_template as q; print(q.__file__)" && PYTHONPATH=$S:test-packages $PY -m unittest qubesadmin.tests.tools.qvm_template qubesadmin.tests.tools.qvm_template_postprocess 2>&1 | tail -3 | tr '\n' ' '); echo ;;
    qubes-core-admin)
        (cd "$S" && $PY -m unittest qubes.tests.tarwriter qubes.tests.backup 2>&1 | tail -3 | tr '\n' ' '); echo ;;
    qubes-core-admin-linux)
        (cd "$S" && PYTHONPATH=$S:$BASE/qubes-core-admin-client $PY -m pytest -p no:cacheprovider -q vmupdate/tests 2>&1 | grep -E "passed|failed" | tail -1) ;;
    qubes-desktop-linux-manager)
        (cd "$S" && PYTHONPATH=$S:$BASE/deps/qubes-core-qrexec:$BASE/qubes-core-admin-client timeout 900 xvfb-run -a $PY -m pytest -p no:cacheprovider -q qui/updater/tests 2>&1 | grep -E "passed|failed" | tail -1) ;;
    esac
    git -C "$BASE/$r" worktree remove --force "$S"
done
