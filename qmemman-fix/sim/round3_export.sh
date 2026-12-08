#!/bin/bash
# Round 3: per-commit check, tags, patch export, git am on fresh GitHub clones, secret scan.
set -u
RUN=/srv/qubes-lab/runs/perf-broad-20261208
F=$RUN/qmemman-fix
REPO=$F/qubes-core-admin
R=$F/results/round3
D=/dev/shm/qmm3
cd $REPO || exit 1
export GIT_MASTER=1 GIT_COMMITTER_NAME=faycalbaklouti GIT_COMMITTER_EMAIL=133955468+faycalbaklouti@users.noreply.github.com

{
    echo "== main (origin/main $(git rev-parse --short origin/main) .. perf/qmemman-series)"
    bash $D/percommit.sh . origin/main perf/qmemman-series $D/pc
    echo "== release4.3 (origin/release4.3 $(git rev-parse --short origin/release4.3) .. perf/qmemman-series-r4.3)"
    bash $D/percommit.sh . origin/release4.3 perf/qmemman-series-r4.3 $D/pc
    echo "== round-3 fixups, each against the round-2 commit (qmemman-fix-r2) / round-2 series commit 2"
    cat $R/fixups-r3-prepost.txt
    echo "00f991c5 amend! commit 2 (first mem_set never skipped): round-2 commit 2 (0dfa0702) + its test: 1 failed (test_021), fixup: 39 passed"
} > $R/series-per-commit.txt 2>&1

git tag -f qmemman-fix-r3 perf/qmemman-churn > /dev/null
git tag -f qmemman-fix-r3-r4.3 perf/qmemman-churn-r4.3 > /dev/null
git tag -f qmemman-series-r3 perf/qmemman-series > /dev/null
git tag -f qmemman-series-r3-r4.3 perf/qmemman-series-r4.3 > /dev/null

# exports (all files below are this task's own; old series files are replaced)
rm -f $F/series-main/*.patch $F/series-release4.3/*.patch
git format-patch -q -o $F/series-main origin/main..perf/qmemman-series
git format-patch -q -o $F/series-release4.3 origin/release4.3..perf/qmemman-series-r4.3
git format-patch -q --stdout origin/main..perf/qmemman-churn > $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch
mkdir -p $F/round3-fixups && rm -f $F/round3-fixups/*.patch
git format-patch -q -o $F/round3-fixups perf/qmemman-churn-dev~2..perf/qmemman-churn-dev
git format-patch -q -o $F/round3-fixups --start-number 3 0dfa0702..00f991c5
git format-patch -q -o $F/round3-fixups --start-number 4 --always 51681300~1..51681300
P=$RUN/patches/qubes-core-admin/qmemman-churn
rm -f $P/series-main/*.patch $P/series-release4.3/*.patch
cp $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch $P/
cp $F/series-main/*.patch $P/series-main/
cp $F/series-release4.3/*.patch $P/series-release4.3/
ls $F/series-main $F/series-release4.3 $F/round3-fixups

# git am on fresh shallow clones from GitHub
for b in main release4.3; do
    case $b in main) dir=series-main ref=perf/qmemman-series;; *) dir=series-release4.3 ref=perf/qmemman-series-r4.3;; esac
    rm -rf $D/am && git clone -q --depth 1 -b $b https://github.com/QubesOS/qubes-core-admin $D/am
    up=$(git -C $D/am rev-parse --short HEAD)
    if git -C $D/am -c commit.gpgsign=false am -q $F/$dir/*.patch; then
        echo "git am $dir on fresh github $b ($up): OK, tree $(git -C $D/am rev-parse --short HEAD^{tree}) vs $ref $(git rev-parse --short $ref^{tree})"
    else
        echo "git am $dir on fresh github $b ($up): FAILED"
    fi
    # the single fix patch alone
    rm -rf $D/am1 && git clone -q --depth 1 -b $b https://github.com/QubesOS/qubes-core-admin $D/am1
    git -C $D/am1 -c commit.gpgsign=false am -q $F/0001-qmemman-do-not-re-balance-surplus-memory-on-every-me.patch && echo "git am 0001 (fix alone) on fresh github $b: OK"
    # the robustness commit alone
    rm -rf $D/am1 && git clone -q --depth 1 -b $b https://github.com/QubesOS/qubes-core-admin $D/am1
    git -C $D/am1 -c commit.gpgsign=false am -q -3 $F/$dir/0005-*.patch && echo "git am 0005 (robustness fix alone) on fresh github $b: OK"
    rm -rf $D/am $D/am1
done | tee $R/git-am.txt

# secret scan of everything exported or written in this round
grep -rEn "BEGIN (OPENSSH|RSA|EC|DSA)? ?PRIVATE KEY|AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|aws_secret_access_key|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|gho_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]+|-----BEGIN PGP PRIVATE" \
    $F/series-main $F/series-release4.3 $F/round3-fixups $F/0001-*.patch $P $R $F/sim/*.py > $D/secret-hits.txt
echo "secret scan hits: $(wc -l < $D/secret-hits.txt)" | tee -a $R/git-am.txt
