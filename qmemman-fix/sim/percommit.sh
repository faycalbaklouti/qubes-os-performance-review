#!/bin/bash
# For each commit of a series: parent tree + the commit's test file (expected
# to fail), then the commit's own tree (expected to pass).
# usage: percommit.sh <repo> <base-ref> <tip-ref> <scratch-dir>
set -e
repo=$1 base=$2 tip=$3 d=$4
for c in $(git -C "$repo" rev-list --reverse "$base..$tip"); do
    rm -rf "$d/p" "$d/c" && mkdir -p "$d/p" "$d/c"
    git -C "$repo" archive "$c~1" qubes | tar -x -C "$d/p"
    git -C "$repo" show "$c:qubes/tests/qmemman.py" > "$d/p/qubes/tests/qmemman.py"
    git -C "$repo" archive "$c" qubes | tar -x -C "$d/c"
    pre=$(cd "$d/p" && PYTHONPATH=. timeout 300 python3 -m pytest -p no:cacheprovider -q --tb=no -rf qubes/tests/qmemman.py 2>&1 | grep -E "^FAILED|passed|failed" | sed "s/^FAILED qubes.tests.qmemman.py:://" | tr "\n" " ")
    post=$(cd "$d/c" && PYTHONPATH=. timeout 300 python3 -m pytest -p no:cacheprovider -q --tb=no qubes/tests/qmemman.py 2>&1 | tail -1)
    echo "$(git -C "$repo" log --format='%h %s' -1 "$c")"
    echo "    parent + its tests: $pre"
    echo "    commit:             $post"
done
rm -rf "$d/p" "$d/c"
