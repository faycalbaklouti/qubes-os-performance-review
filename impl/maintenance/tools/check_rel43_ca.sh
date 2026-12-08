#!/bin/bash
# release4.3 backport check for the tarwriter commit: the code hunk applies as
# is; the test hunk only needs a different anchor (release4.3 has no
# test_013), so append the same test methods at the end of the test class.
set -uo pipefail
BASE=/srv/qubes-lab/runs/perf-broad-20261208/impl/maintenance
P=/srv/qubes-lab/runs/perf-broad-20261208/patches/qubes-core-admin
S=$BASE/scratch-r43-ca
git -C "$BASE/qubes-core-admin" worktree add -q --detach "$S" origin/release4.3
trap 'git -C "$BASE/qubes-core-admin" worktree remove --force "$S"' EXIT
cd "$S"
git apply --include=qubes/tarwriter.py "$P"/0001-*.patch && echo "code hunk applied to release4.3"
# test file from perf/maintenance, minus test_013 (not in release4.3)
git -C "$BASE/qubes-core-admin" show perf/maintenance:qubes/tests/tarwriter.py | python3 -c '
import sys
text = sys.stdin.read()
start = text.index("    def test_013_compress_program_failed(self):")
end = text.index("    def test_020_sparse_map_buffer_boundaries(self):")
sys.stdout.write(text[:start] + text[end:])' > qubes/tests/tarwriter.py
git diff --stat
"$BASE/venv/bin/python" -m unittest -v qubes.tests.tarwriter 2>&1 | grep -E "test_02|^Ran|^OK|FAILED"
echo "-- without the code hunk (release4.3 tarwriter.py):"
git checkout -q -- qubes/tarwriter.py
"$BASE/venv/bin/python" -m unittest qubes.tests.tarwriter 2>&1 | grep -E "^(FAIL|ERROR):|^AssertionError|^Ran|^OK|FAILED"
