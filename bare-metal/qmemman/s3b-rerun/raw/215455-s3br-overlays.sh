#!/bin/bash
# perf2bm scenario 3b rerun (dom0): (re)build the two overlays from dom0's installed qubes package and the pushed files:
# $Q/overlay from $Q/patched-files (PR #1006 as reviewed, arm "patched") and $Q/overlay-fix from $Q/patched-fix-files
# (the PR plus commit 3, arm "fix"). Rerunnable: run it again after the fix files were pushed again. It refuses while a
# test daemon unit exists, builds each overlay next to the old one and swaps it in only after the sha256 check passed.
set -u
Q=/root/perf2bm-s3br; SP=/usr/lib/python3.13/site-packages
FILES="qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py"
if systemctl list-units --all --plain --no-legend 'perf2bm-qmd-*' | grep -q .; then
  echo "STOP: a test daemon unit exists"; systemctl list-units --all --plain --no-legend 'perf2bm-qmd-*'; exit 1
fi
echo "== installed files"; sha256sum $SP/qubes/qmemman/systemstate.py $SP/qubes/qmemman/algo.py $SP/qubes/tools/qmemmand.py /usr/bin/qmemmand
for pair in overlay:patched-files overlay-fix:patched-fix-files; do
  o=${pair%%:*}; src=$Q/${pair##*:}
  echo "== $o from $src"
  (cd "$src" && sha256sum -c SHA256SUMS) || { echo "STOP: $src does not match its SHA256SUMS"; exit 1; }
  rm -rf "${Q:?}/$o.new"; mkdir -p "$Q/$o.new"
  cp -a $SP/qubes "$Q/$o.new/"
  find "$Q/$o.new/qubes" -name __pycache__ -type d -prune -exec rm -rf {} +
  for f in $FILES; do cp -f "$src/$f" "$Q/$o.new/$f"; done
  (cd "$Q/$o.new" && sha256sum -c "$src/SHA256SUMS") || { echo "STOP: $o.new does not match"; exit 1; }
  echo "diff -rq against the installed package (only the 3 files expected):"
  diff -rq -x __pycache__ $SP/qubes "$Q/$o.new/qubes"
  cp -f "$src/SOURCE" "$Q/$o.new/SOURCE" || { echo "STOP: $src/SOURCE missing"; exit 1; }
  echo "source: $(cat "$Q/$o.new/SOURCE")"
  rm -rf "${Q:?}/$o"; mv "$Q/$o.new" "$Q/$o"
  PYTHONPATH=$Q/$o python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, s.MIN_SURPLUS_BALANCE_INTERVAL_S, s.MAX_GROWTH_WITHOUT_BALANCE >> 20, hasattr(s.SystemState(), "last_balance_max"))'
done
python3 -c 'import qubes.qmemman.systemstate as s; print(s.__file__, hasattr(s, "MIN_SURPLUS_BALANCE_INTERVAL_S"))'
(cd $Q && sha256sum overlay/qubes/qmemman/systemstate.py overlay/qubes/tools/qmemmand.py overlay-fix/qubes/qmemman/systemstate.py overlay-fix/qubes/tools/qmemmand.py) | tee $Q/overlay-sums.txt
echo "OVERLAYS_OK $(date -u +%FT%TZ)"
