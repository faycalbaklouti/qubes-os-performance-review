#!/bin/bash
# per-commit pre/post pytest on fresh upstream clones with the series applied by git am
W=/dev/shm/fable-r2-qmm
for b in main release4.3; do
  cd $W/up-$b || exit 1
  tip=$(git rev-parse HEAD)
  for k in 1 2 3 4; do
    c=$(git rev-parse $tip~$((4-k)))
    git checkout -q $c~1; git checkout -q $c -- qubes/tests/qmemman.py
    pre=$(python3 -m pytest qubes/tests/qmemman.py -q -p no:cacheprovider 2>&1 | tail -1)
    prefail=$(python3 -m pytest qubes/tests/qmemman.py -q -p no:cacheprovider 2>&1 | grep "^FAILED" | sed "s/ - .*//; s/.*:://" | tr "\n" " ")
    git checkout -q -f $c
    post=$(python3 -m pytest qubes/tests/qmemman.py -q -p no:cacheprovider 2>&1 | tail -1)
    echo "[$b] commit $k $(git log --format=%s -1 | cut -c1-60)"
    echo "    parent+tests: $pre"
    [ $k -gt 1 ] && echo "    failing on parent: $prefail"
    echo "    commit      : $post"
  done
  git checkout -q -f $tip
done
