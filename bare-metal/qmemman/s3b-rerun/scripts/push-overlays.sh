#!/bin/bash
# perf2bm scenario 3b rerun (AWS): check both arms' qmemman files, push them into dom0 and (re)build the overlays there
# (kit/build-overlays.sh through bin/d0run). Rerunnable: run it again if commit 3 is rebuilt after its review. It stops
# before touching dom0 when a check fails:
#   - "fix": pr1006-split/overlay-fix-v3/patched (candidate commit 3 v3, 9371b20a) must match its SHA256SUMS, and every
#     sum and the commit id must appear in pr1006-split/FACTS.md;
#   - "patched": qmemman/overlay-build/patched must still have the sums the first 3b run used (PR head 221dc04 on 4.3.53).
# Use --check to run only the AWS-side checks.
set -u
R=<lab-run>; QM=$R/qmemman; RR=$QM/s3b-rerun; Q=/root/perf2bm-s3br
FIX=$R/pr1006-split/overlay-fix-v3/patched; PAT=$QM/overlay-build/patched; FACTS=$R/pr1006-split/FACTS.md
FIX_COMMIT=9371b20a6f3aafbb8358d4ac35d3c2549f41ad29
FILES="qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py"
ST=$RR/stage
echo "== fix arm: $FIX"
[ -f "$FIX/SHA256SUMS" ] || { echo "STOP: $FIX/SHA256SUMS missing"; exit 1; }
(cd "$FIX" && sha256sum -c SHA256SUMS) || { echo "STOP: the fix files do not match their SHA256SUMS"; exit 1; }
for f in $FILES; do grep -q "  $f\$" "$FIX/SHA256SUMS" || { echo "STOP: $f not listed in $FIX/SHA256SUMS"; exit 1; }; done
for s in $(cut -c1-64 "$FIX/SHA256SUMS"); do
  grep -q "$s" "$FACTS" || { echo "STOP: $s is not in FACTS.md"; exit 1; }
done
grep -q "$FIX_COMMIT" "$FACTS" || { echo "STOP: commit $FIX_COMMIT is not in FACTS.md"; exit 1; }
echo "fix sums and commit $FIX_COMMIT found in FACTS.md: $(cut -c1-12 "$FIX/SHA256SUMS" | tr '\n' ' ')"
echo "== patched arm: $PAT"
rm -rf "$ST"; mkdir -p "$ST/patched-files" "$ST/patched-fix-files"
printf '%s  %s\n' \
  5e638f387f7d10b8759c38a403edbc3db9eaa8c3b126c28866fe7400200a39dc qubes/qmemman/systemstate.py \
  ba21c619a69f708e3c0b8243ccb73a9d23d55d4b9065dbbc7a2f003047d0edb9 qubes/tools/qmemmand.py \
  5047b67a2f78d4dc48c84fe180cec5db9e6d3fc953eaf88dadc1e9a0731f4d2f qubes/tests/qmemman.py > "$ST/patched-files/SHA256SUMS"
(cd "$PAT" && sha256sum -c "$ST/patched-files/SHA256SUMS") || { echo "STOP: the patched files changed"; exit 1; }
tar -C "$PAT" -cf - $FILES | tar -C "$ST/patched-files" -xf -
tar -C "$FIX" -cf - SHA256SUMS $FILES | tar -C "$ST/patched-fix-files" -xf -
(cd "$ST/patched-files" && sha256sum -c SHA256SUMS) && (cd "$ST/patched-fix-files" && sha256sum -c SHA256SUMS) || { echo "STOP: staging failed"; exit 1; }
echo "patched: PR #1006 head 221dc04 on qubes-core-dom0 4.3.53, from qmemman/overlay-build/patched, systemstate.py $(cut -c1-12 "$ST/patched-files/SHA256SUMS" | head -1)" > "$ST/patched-files/SOURCE"
echo "fix: candidate commit 3 v3 $FIX_COMMIT (branch split/pr1006-v3) on PR #1006 on 4.3.53, from pr1006-split/overlay-fix-v3/patched, systemstate.py $(cut -c1-12 "$ST/patched-fix-files/SHA256SUMS" | head -1); commit 3 v2 (2ca9c03f) not run" > "$ST/patched-fix-files/SOURCE"
cat "$ST/patched-files/SOURCE" "$ST/patched-fix-files/SOURCE"
echo "CHECKS_OK $(date -u +%FT%TZ)"
[ "${1:-}" = --check ] && exit 0
for d in patched-files patched-fix-files; do
  tar -C "$ST/$d" -cf - . | $QM/bin/d0 "rm -rf $Q/$d.new && mkdir -p $Q/$d.new && tar -C $Q/$d.new -xf - && cd $Q/$d.new && sha256sum -c SHA256SUMS && rm -rf $Q/$d && mv $Q/$d.new $Q/$d"
  echo "push $d rc=$?"
done
$RR/bin/d0run s3br-overlays < $RR/kit/build-overlays.sh
