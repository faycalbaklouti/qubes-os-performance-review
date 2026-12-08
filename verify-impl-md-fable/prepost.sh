#!/bin/bash
# fable verifier: tests of commit C against code of C^ (PRE) and C (POST). Run under systemd-run MemoryMax.
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208
V=$R/verify-impl-md-fable
PY=$R/impl/maintenance/venv/bin/python
QREXEC=$R/impl/maintenance/deps/qubes-core-qrexec
GB=$R/impl/dom0-desktop/pydeps
CAC_MAIN=$R/impl/maintenance/qubes-core-admin-client   # only used as dependency for cal/dlm tests
filt() { grep -E '^(FAIL|ERROR|FAILED|PASSED)[: ]|^E  |^AssertionError|^Ran |^OK|^FAILED|[0-9]+ (passed|failed)|__file__' | cut -c1-200 | head -${1:-14}; }
one() { # src commit testpaths -- cmd...
  local src=$1 commit=$2 tests=$3; shift 3
  local parent; parent=$(git -C $src rev-parse --short "$commit^")
  local S=$V/wt
  for code in "$parent" "$commit"; do
    rm -rf "$S"; git clone -q --local --no-checkout "$src" "$S" || return
    git -C "$S" checkout -q --detach "$code"
    git -C "$S" checkout -q "$commit" -- $tests
    echo "### $(basename $src) tests of $commit on code of $code ($( [ $code = $parent ] && echo PRE || echo POST))"
    (cd "$S" && export S && timeout 600 bash -c "$*" 2>&1 | filt)
  done
  rm -rf "$S"
}
M=$R/impl/maintenance; D=$R/impl/dom0-desktop
case "${1:-all}" in
cac-m|all) one $M/qubes-core-admin-client 93840cc "qubesadmin/tests/tools/qvm_template.py qubesadmin/tests/tools/qvm_template_postprocess.py" \
  "PYTHONPATH=\$S:\$S/test-packages $PY -c 'import qubesadmin.tools.qvm_template as q; print(\"__file__\", q.__file__)'; PYTHONPATH=\$S:\$S/test-packages $PY -m unittest qubesadmin.tests.tools.qvm_template qubesadmin.tests.tools.qvm_template_postprocess" ;;&
ca|all) one $M/qubes-core-admin 0aa8b8e "qubes/tests/tarwriter.py" "$PY -m unittest qubes.tests.tarwriter" ;;&
cal-a|all) one $M/qubes-core-admin-linux 38be572 "vmupdate/tests/test_qube_connection.py" \
  "PYTHONPATH=\$S:$CAC_MAIN $PY -m pytest -p no:cacheprovider -q -rf vmupdate/tests" ;;&
cal-b|all) one $M/qubes-core-admin-linux cd5dd0a "vmupdate/tests/test_vmupdate.py" \
  "PYTHONPATH=\$S:$CAC_MAIN $PY -m pytest -p no:cacheprovider -q -rf vmupdate/tests" ;;&
dlm-m|all) one $M/qubes-desktop-linux-manager 8cbbf07 "qui/updater/tests/test_progress_page.py" \
  "PYTHONPATH=\$S:$QREXEC:$CAC_MAIN xvfb-run -a $PY -m pytest -p no:cacheprovider -q -rf qui/updater/tests" ;;&
dlm-d|all) for c in be7b8c3 9ee965d 771b68a; do one $D/qubes-desktop-linux-manager $c "qui/tests" \
  "PYTHONPATH=\$S:$D/qubes-core-admin-client:$QREXEC:$GB xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests/test_disk_space.py"; done
  one $D/qubes-desktop-linux-manager 4aef464 "qui/tests" \
  "PYTHONPATH=\$S:$D/qubes-core-admin-client:$QREXEC:$GB xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests" ;;&
cac-d|all) one $D/qubes-core-admin-client 1e5b4b3 "qubesadmin/tests" \
  "PYTHONPATH=\$S/test-packages:\$S python3 -m pytest -p no:cacheprovider -q -s -rf qubesadmin/tests/app.py" ;;
esac
