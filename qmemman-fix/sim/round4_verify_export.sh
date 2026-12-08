#!/bin/bash
# Round 4 (wording + test guard): per-commit tests in a memory-limited scope, runners, lint,
# guard check on the final tips, tags, exports, git am on fresh GitHub clones, secret scan.
# Prints summary lines only; details go to results/round4/.
set -u
RUN=/srv/qubes-lab/runs/perf-broad-20261208
F=$RUN/qmemman-fix
REPO=$F/qubes-core-admin
R=$F/results/round4
D=${QMM_SCRATCH:-/dev/shm/qmm4}
V=$D/venv/bin
SCOPE="systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 --"
cd $REPO || exit 1
export GIT_MASTER=1 GIT_COMMITTER_NAME=faycalbaklouti GIT_COMMITTER_EMAIL=133955468+faycalbaklouti@users.noreply.github.com
mkdir -p $R

# 1. per commit, both branches, all pytest runs inside one 4G scope per branch
{
    echo "== main (origin/main $(git rev-parse --short origin/main) .. perf/qmemman-series), scope MemoryMax=4G MemorySwapMax=0"
    $SCOPE bash $F/sim/percommit.sh . origin/main perf/qmemman-series $D/pc
    echo "== release4.3 (origin/release4.3 $(git rev-parse --short origin/release4.3) .. perf/qmemman-series-r4.3), same scope"
    $SCOPE bash $F/sim/percommit.sh . origin/release4.3 perf/qmemman-series-r4.3 $D/pc
} > $R/series-per-commit.txt 2>&1
echo "per-commit (pre -> post):"
grep -E "^(==|[0-9a-f]{8} )|parent|commit:" $R/series-per-commit.txt | awk '/^==/{print; next} /^[0-9a-f]{8} /{h=$1; next} /parent/{n=split($0,a," "); for(i=1;i<=n;i++) if(a[i]=="failed,"){pre=a[i-1]" failed"}; next} /commit:/{post=$2" "$3; print "  " h ": " pre " -> " post}'

# 2. runners and lint on both tips
for ref in perf/qmemman-series perf/qmemman-series-r4.3; do
    rm -rf $D/t && mkdir -p $D/t && git archive $ref | tar -x -C $D/t
    (cd $D/t && echo "$ref $(git -C $REPO rev-parse --short $ref): unittest $($SCOPE env PYTHONPATH=. python3 -m unittest qubes.tests.qmemman 2>&1 | tail -1) | qubes.tests.run $($SCOPE env PYTHONPATH=. QUBES_TEST=1 python3 -m qubes.tests.run qubes.tests.qmemman 2>&1 | grep -E "^Ran" | cut -d' ' -f2) tests $($SCOPE env PYTHONPATH=. QUBES_TEST=1 python3 -m qubes.tests.run qubes.tests.qmemman 2>&1 | grep -E "^(OK|FAILED)") | black: $($V/black --check -l 80 qubes/qmemman/algo.py qubes/qmemman/domainstate.py qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py 2>&1 | tail -1) | pylint: $($V/pylint --rcfile=.pylintrc --score=y qubes/qmemman/algo.py qubes/qmemman/domainstate.py qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py 2>&1 | grep -E "rated|: [CRWEF][0-9]" | head -3 | tr '\n' ' ')")
done | tee $R/runners-lint.txt
rm -rf $D/t

# 3. guard check on the final tips: round-3 test file (no guard) vs final test file, mutant and real code
for spec in perf/qmemman-series:qmemman-series-r3 perf/qmemman-series-r4.3:qmemman-series-r3-r4.3; do
    ref=${spec%%:*} old=${spec#*:}
    git show $old:qubes/tests/qmemman.py > $D/old.py
    git show $ref:qubes/tests/qmemman.py > $D/new.py
    bash $D/guard_check.sh $ref $D/old.py $D/new.py $R/guard-check.txt > /dev/null 2>&1
done
echo "guard check (results/round4/guard-check.txt):"
grep -E "^(code|mutant|real)" $R/guard-check.txt | sed -n '6,15p' | cut -c1-120

# 4. tags
git tag -f qmemman-fix-r4 perf/qmemman-churn > /dev/null
git tag -f qmemman-fix-r4-r4.3 perf/qmemman-churn-r4.3 > /dev/null
git tag -f qmemman-series-r4 perf/qmemman-series > /dev/null
git tag -f qmemman-series-r4-r4.3 perf/qmemman-series-r4.3 > /dev/null

# 5. exports (this task's own files, replaced)
rm -f $F/series-main/*.patch $F/series-release4.3/*.patch
git format-patch -q -o $F/series-main origin/main..perf/qmemman-series
git format-patch -q -o $F/series-release4.3 origin/release4.3..perf/qmemman-series-r4.3
git format-patch -q --stdout origin/main..perf/qmemman-churn > $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch
mkdir -p $F/round4-fixups && rm -f $F/round4-fixups/*.patch
git format-patch -q --always -o $F/round4-fixups perf/qmemman-churn-dev~2..perf/qmemman-churn-dev
git format-patch -q --always --start-number 3 -o $F/round4-fixups perf/qmemman-series-dev~1..perf/qmemman-series-dev
P=$RUN/patches/qubes-core-admin/qmemman-churn
rm -f $P/series-main/*.patch $P/series-release4.3/*.patch
cp $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch $P/
cp $F/series-main/*.patch $P/series-main/
cp $F/series-release4.3/*.patch $P/series-release4.3/
echo "exported: series-main $(ls $F/series-main | wc -l), series-release4.3 $(ls $F/series-release4.3 | wc -l), round4-fixups $(ls $F/round4-fixups | wc -l), patches/ copies $(ls $P/series-main $P/series-release4.3 | grep -c patch)"

# 6. git am on fresh shallow GitHub clones
for b in main release4.3; do
    case $b in main) dir=series-main ref=perf/qmemman-series;; *) dir=series-release4.3 ref=perf/qmemman-series-r4.3;; esac
    rm -rf $D/am && git clone -q --depth 1 -b $b https://github.com/QubesOS/qubes-core-admin $D/am
    up=$(git -C $D/am rev-parse --short HEAD)
    if git -C $D/am -c commit.gpgsign=false am -q $F/$dir/*.patch; then
        echo "git am $dir on fresh github $b ($up): OK, tree $(git -C $D/am rev-parse --short HEAD^{tree}) vs $ref $(git rev-parse --short $ref^{tree})"
    else
        echo "git am $dir on fresh github $b ($up): FAILED"
    fi
    rm -rf $D/am && git clone -q --depth 1 -b $b https://github.com/QubesOS/qubes-core-admin $D/am
    git -C $D/am -c commit.gpgsign=false am -q $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch && echo "git am 0001 (fix alone) on fresh github $b: OK"
    rm -rf $D/am
done | tee $R/git-am.txt

# 7. secret scan
grep -rEn "BEGIN (OPENSSH|RSA|EC|DSA)? ?PRIVATE KEY|AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|aws_secret_access_key|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|gho_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]+|-----BEGIN PGP PRIVATE" \
    $F/series-main $F/series-release4.3 $F/round4-fixups $F/0001-*.patch $P $R > $D/secret-hits.txt
echo "secret scan hits: $(wc -l < $D/secret-hits.txt)" | tee -a $R/git-am.txt
