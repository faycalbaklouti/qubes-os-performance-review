#!/bin/bash
# Scenario runs for the vmupdate commits (scratch worktrees, removed at the end):
#  1. upstream main + the new tests of both commits
#  2. upstream main + the reviewer's prototype (no validation) + new tests
#  3. upstream main + commit B only (print-on-change, no validation) + new tests
set -uo pipefail
BASE=/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance
REPO=$BASE/qubes-core-admin-linux
S=$BASE/scratch-cal
PY=$BASE/venv/bin/python
A=$(git -C "$REPO" rev-parse HEAD~1)
B=$(git -C "$REPO" rev-parse HEAD)
TESTS="vmupdate/tests/test_qube_connection.py::test_progress_from_qube_is_finite_and_limited
vmupdate/tests/test_qube_connection.py::test_text_from_qube_is_not_progress
vmupdate/tests/test_qube_connection.py::test_progress_from_qube_printed_for_gui
vmupdate/tests/test_vmupdate.py::test_progress_lines_grow_linearly"
rm -rf "$S"
trap 'git -C "$REPO" worktree remove --force "$S" 2>/dev/null; rm -rf "$S"' EXIT
run() {
    echo "== $1"
    (cd "$S" && $PY -m pytest -p no:cacheprovider -q $TESTS 2>&1 |
        grep -E "^(FAILED|ERROR)|^E +(ValueError|OverflowError|IndexError|AssertionError|assert)|passed|failed" | head -12)
}
git -C "$REPO" worktree add -q --detach "$S" origin/main
git -C "$S" checkout -q "$B" -- vmupdate/tests/test_qube_connection.py vmupdate/tests/test_vmupdate.py
run "1. upstream main, new tests"
git -C "$S" apply "$BASE/../../maintenance/proposed-vmupdate-progress-lines.diff"
run "2. upstream main + reviewer prototype (proposed-vmupdate-progress-lines.diff), new tests"
git -C "$S" checkout -q origin/main -- vmupdate/update_manager.py
git -C "$S" checkout -q "$B" -- vmupdate/update_manager.py
run "3. upstream main + commit B only (no validation in _collect_stderr), new tests"
git -C "$S" checkout -q "$B" -- vmupdate/qube_connection.py
run "4. both commits (= perf/maintenance), new tests"
