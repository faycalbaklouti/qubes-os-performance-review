#!/bin/bash
# Final branch layout (commit messages only; trees are checked to be unchanged):
#   perf/filecopy-crc                 primary: slicing-by-4 + 64 KiB buffer, on main
#   perf/filecopy-crc-slice8-rejected rejected alternative: slicing-by-8 + 64 KiB buffer, on main
#   tags reviewed-slice4 / reviewed-slice8 / reviewed-slice8-release4.3: the states the verifiers reviewed
set -eu
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/filecopy-crc
cd "$I/qubes-linux-utils"
export GIT_MASTER=1
G="git -c user.name=faycalbaklouti -c user.email=133955468+faycalbaklouti@users.noreply.github.com"

git tag -f reviewed-slice4 411fdc3 >/dev/null
git tag -f reviewed-slice8 f83ee6f >/dev/null
git tag -f reviewed-slice8-release4.3 105dde7 >/dev/null

amend_series() { # branch msg1-file msg2-file
    local b=$1 t1 t2
    t1=$(git rev-parse "$b~1^{tree}"); t2=$(git rev-parse "$b^{tree}")
    local tip; tip=$(git rev-parse "$b")
    git checkout -q --detach "$b~1"
    $G commit -q --amend -F "$2"
    $G cherry-pick "$tip" >/dev/null
    $G commit -q --amend -F "$3"
    [ "$(git rev-parse HEAD~1^{tree})" = "$t1" ] && [ "$(git rev-parse HEAD^{tree})" = "$t2" ] || { echo "TREE CHANGED for $b"; exit 1; }
    git branch -f "$b" HEAD
    git checkout -q "$b"
    echo "$b: $(git log --oneline -2 | tr '\n' ' ') (trees unchanged)"
}

# primary
amend_series perf/filecopy-crc ../msg1-s4-final.txt ../msg2-s4-final.txt

# rejected: same messages as reviewed, minus the unsupported qrexec sentence, plus the
# both-ends condition next to the 0.7 figure
git show -s --format=%B perf/filecopy-crc-slice8-rejected~1 > ../msg1-s8.txt
git show -s --format=%B perf/filecopy-crc-slice8-rejected > ../msg2-s8.txt
python3 - <<'EOF'
import re
p1, p2 = "../msg1-s8.txt", "../msg2-s8.txt"
s = open(p1).read()
old = ("sending side and from 2.4 to 1.05 seconds on the receiving side. A\n"
       "copy between qubes is still limited by the qrexec data channel, so\n"
       "this mostly saves CPU time rather than making copies faster.\n")
new = ("sending side and from 2.4 to 1.05 seconds on the receiving side. This\n"
       "is not shown to make copies between qubes finish sooner.\n")
assert s.count(old) == 1
open(p1, "w").write(s.replace(old, new).rstrip("\n") + "\n")
s = open(p2).read()
old = ("on the receiving side. Together with the previous commit the CPU time\n"
       "per GiB copied goes from about 2.1 to 0.7 seconds on the sending side\n"
       "and from 2.4 to 0.7 seconds on the receiving side.\n")
new = ("on the receiving side. With both ends using this commit and the\n"
       "previous one, the CPU time per GiB copied goes from about 2.1 to 0.7\n"
       "seconds on the sending side and from 2.4 to 0.7 seconds on the\n"
       "receiving side; a new receiver behind an old sender still gets 4 KiB\n"
       "pieces and needs about 1.2 seconds. This is not shown to make copies\n"
       "between qubes finish sooner.\n")
assert s.count(old) == 1
open(p2, "w").write(s.replace(old, new).rstrip("\n") + "\n")
EOF
amend_series perf/filecopy-crc-slice8-rejected ../msg1-s8.txt ../msg2-s8.txt

git branch -D perf/filecopy-crc-slice4 perf/filecopy-crc-slice8-rejected-release4.3 >/dev/null
git checkout -q perf/filecopy-crc
rm -f ../msg1-s8.txt ../msg2-s8.txt ../msg1-s4-final.txt ../msg2-s4-final.txt ../msg1-s4-prov.txt
for c in perf/filecopy-crc~1 perf/filecopy-crc perf/filecopy-crc-slice8-rejected~1 perf/filecopy-crc-slice8-rejected; do
    printf '%s: qrexec-data-channel sentence %s, Co-authored-by %s, Signed-off-by %s\n' "$(git rev-parse --short $c)" \
        "$(git show -s --format=%B $c | grep -c 'qrexec data channel' || true)" \
        "$(git show -s --format=%B $c | grep -c '^Co-authored-by: sisyphus-dev-ai' || true)" \
        "$(git show -s --format=%B $c | grep -c '^Signed-off-by' || true)"
done
git branch -vv | cut -c1-100
git tag -l 'reviewed-*'
