#!/bin/bash
# Export the PRIMARY (slicing-by-4) and REJECTED (slicing-by-8) series, apply the primary to
# release4.3 and test it there, CI-like coverage run and ABI/section check of the primary.
set -u
ulimit -c 0
T=/srv/qubes-lab/runs/perf-broad-20261208
I=$T/impl/filecopy-crc
R=$I/qubes-linux-utils
PD=$T/patches/qubes-linux-utils
G="git -c user.name=faycalbaklouti -c user.email=133955468+faycalbaklouti@users.noreply.github.com"
export GIT_MASTER=1

# 1. exports (replace this topic's earlier files only)
rm -f "$PD"/filecopy-crc-0001-*.patch "$PD"/filecopy-crc-0002-*.patch "$PD"/filecopy-crc-ALTERNATIVE-slice4-*.patch \
      "$PD"/filecopy-crc-PRIMARY-*.patch "$PD"/filecopy-crc-REJECTED-*.patch
X=$(mktemp -d -p "$I")
git -C "$R" format-patch -q -2 -o "$X/p" perf/filecopy-crc
git -C "$R" format-patch -q -2 -o "$X/r" perf/filecopy-crc-slice8-rejected
for f in "$X"/p/*.patch; do cp "$f" "$PD/filecopy-crc-PRIMARY-slice4-$(basename "$f")"; done
for f in "$X"/r/*.patch; do cp "$f" "$PD/filecopy-crc-REJECTED-slice8-$(basename "$f")"; done
rm -rf "$X"
ls -la "$PD" | grep filecopy-crc
{
echo "### exported $(date -u +%FT%TZ)"
(cd "$PD" && sha256sum filecopy-crc-*.patch)
} > "$I/logs/exports.txt"

# 2. primary on release4.3 via git am of the exported files, then make check with sanitizers
W=$(mktemp -d -p "$I")
git -C "$R" worktree add -q --detach "$W/wt" origin/release4.3
(cd "$W/wt" && $G am -q "$PD"/filecopy-crc-PRIMARY-slice4-000*.patch) || { echo "git am FAILED on release4.3"; exit 1; }
git -C "$R" branch -f perf/filecopy-crc-release4.3 "$(git -C "$W/wt" rev-parse HEAD)"
{
echo "### release4.3: patches/qubes-linux-utils/filecopy-crc-PRIMARY-slice4-000{1,2}-*.patch applied with git am on origin/release4.3 ($(git -C "$R" log --oneline -1 origin/release4.3)) -> branch perf/filecopy-crc-release4.3, $(date -u +%FT%TZ)"
git -C "$R" log --oneline -3 perf/filecopy-crc-release4.3
echo "qrexec-lib and .gitignore identical to perf/filecopy-crc: $(git -C "$R" diff --quiet perf/filecopy-crc perf/filecopy-crc-release4.3 -- qrexec-lib .gitignore && echo yes || echo NO)"
cd "$W/wt/qrexec-lib"
export CFLAGS="-Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer" LDFLAGS="-fsanitize=address,undefined"
echo "CFLAGS=$CFLAGS"
( time make NO_REBUILD_TABLE=1 check ) 2>&1 | grep -v -E '^(gcc|libs=)'
echo "exit status: ${PIPESTATUS[0]}"
} > "$I/logs/s4-release43.txt" 2>&1
git -C "$R" worktree remove --force "$W/wt"; rm -rf "$W"

# 3. CI-like coverage run (.gitlab-ci.yml) on the primary
W=$(mktemp -d -p "$I")
git -C "$R" archive perf/filecopy-crc qrexec-lib | tar -x -C "$W"
(
cd "$W/qrexec-lib"
echo "### CI-like run (.gitlab-ci.yml): CFLAGS=\"--coverage -DCOVERAGE\" LDFLAGS=--coverage make -C qrexec-lib check NO_REBUILD_TABLE=1, perf/filecopy-crc $(git -C "$R" rev-parse --short perf/filecopy-crc), $(date -u +%FT%TZ)"
export CFLAGS="--coverage -DCOVERAGE" LDFLAGS=--coverage
( time make NO_REBUILD_TABLE=1 check ) 2>&1 | grep -v -E '^(gcc|libs=)'
echo "exit status: ${PIPESTATUS[0]}"
gcov -n crc32.c copy-file.c 2>/dev/null | grep -A1 -E "^File .(crc32|copy-file).c"
) > "$I/logs/s4-ci-coverage-check.txt" 2>&1
rm -rf "$W"

# 4. ABI and section sizes: upstream build vs primary build (both upstream Makefile flags)
L=$I/bench/libs
{
echo "### ABI check: upstream main build (stock) vs primary build (s4both), $(date -u +%FT%TZ)"
diff <(nm -D --defined-only "$L/stock/libqubes-rpc-filecopy.so.2" | awk '{print $2, $3}') \
     <(nm -D --defined-only "$L/s4both/libqubes-rpc-filecopy.so.2" | awk '{print $2, $3}') &&
    echo "exported symbols identical ($(nm -D --defined-only "$L/s4both/libqubes-rpc-filecopy.so.2" | wc -l) symbols)"
for v in stock s4both both; do
    echo "$v: NEEDED $(readelf -d "$L/$v/libqubes-rpc-filecopy.so.2" | grep NEEDED | grep -o '\[.*\]' | tr '\n' ' ') .text $(size -A "$L/$v/libqubes-rpc-filecopy.so.2" | awk '$1==".text"{print $2}') .rodata $(size -A "$L/$v/libqubes-rpc-filecopy.so.2" | awk '$1==".rodata"{print $2}')"
done
echo "(both = rejected slicing-by-8 build, for comparison)"
} > "$I/logs/s4-abi-check.txt" 2>&1
cat "$I/logs/exports.txt" "$I/logs/s4-release43.txt" "$I/logs/s4-ci-coverage-check.txt" "$I/logs/s4-abi-check.txt"
