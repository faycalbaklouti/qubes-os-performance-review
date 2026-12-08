#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208; V=$R/verify-impl-md-fable; S=$V/dlm-new; P=$R/patches/qubes-desktop-linux-manager
QREXEC=$R/impl/maintenance/deps/qubes-core-qrexec; GB=$R/impl/dom0-desktop/pydeps; D=$R/impl/dom0-desktop
cd $S; git checkout -q -B fable-check origin/main
export GIT_COMMITTER_NAME=verifier GIT_COMMITTER_EMAIL=verifier@invalid
for p in $P/dom0-desktop-000[1-4]-* $P/0001-qui-updater-*; do
  if git am -q --3way "$p" >/dev/null 2>&1; then echo "APPLIES  $(basename $p | cut -c1-60)"; else echo "CONFLICT $(basename $p | cut -c1-60): $(git diff --name-only --diff-filter=U | tr '\n' ' ')"; git am --abort; fi
done
git log --oneline origin/main..HEAD | cut -c1-90
echo "tests on upstream 969aa38 + applied patches:"
PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 900 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests qui/updater/tests 2>&1 | grep -E "^FAILED|passed|failed" | cut -c1-200 | head
git checkout -q --detach origin/main
echo "pristine upstream 969aa38:"
PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 900 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests qui/updater/tests 2>&1 | grep -E "^FAILED|passed|failed" | cut -c1-200 | head
