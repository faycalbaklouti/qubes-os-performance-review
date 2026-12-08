#!/bin/bash
# vm-idle (v2) verification of qrexec-agent child processes: signal state and
# SIGTERM behaviour of every child type, as the test user and as root (PAM
# path of do_exec()), plus the committed tests, on several trees.
# Usage: qrx-childstate.sh setup | run TREE... | root TREE [pytest args]
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch
L=$I/logs
R=$I/qubes-core-qrexec
T=$I/scripts/qrx-run-tests.sh
TEST=qrexec/tests/socket/test_vmidle_childstate.py
set -u
mk() {  # name base [diff]
    git -C $R worktree remove --force "$S/$1" 2>/dev/null
    git -C $R worktree add -q --detach "$S/$1" "$2" || exit 1
    if [ -n "${3-}" ]; then git -C "$S/$1" apply "$3" || exit 1; fi
    cp $I/scripts/test_vmidle_childstate.py "$S/$1/qrexec/tests/socket/"
    # the committed tests of the branch for that base, to run them on every tree
    case $2 in
        *release4.3*|r43-*) src=r43-check/vm-idle ;;
        *) src=perf/vm-idle ;;
    esac
    git -C $R show $src:qrexec/tests/socket/agent.py > "$S/$1/qrexec/tests/socket/agent.py"
}
root() {  # tree [pytest args]: run as root in a private mount namespace with a test-only PAM config
    local w=$1; shift
    systemd-run --user --scope --quiet -p MemoryMax=4G -p MemorySwapMax=0 -- sudo unshare -m sh -c "mount --bind $I/deps/pam.d /etc/pam.d && cd $S/$w && exec env -i PATH=$I/venv/bin:/usr/bin:/bin HOME=/root USER=root LOGNAME=root ASAN_OPTIONS=leak_check_at_exit=0 PYTHONDONTWRITEBYTECODE=1 $I/venv/bin/python -m pytest -p no:cacheprovider -v -s $*"
}
case $1 in
setup)
    mk cs-upstream origin/main
    mk cs-wakeup-only origin/main $I/scripts/wakeup-only-intermediate.diff
    mk cs-branch perf/vm-idle
    mk cs-r43 origin/release4.3
    mk cs-r43-branch r43-check/vm-idle
    ;;
root)
    shift; root "$@" ;;
run)
    shift
    for w in "$@"; do
        $T $S/$w -v -s $TEST > $L/v3-$w-user.txt 2>&1; echo "$w user rc=$?"
        root $w $TEST > $L/v3-$w-root.txt 2>&1; echo "$w root rc=$?"
        grep -ohE "(STATE|SIGTERM) .*" $L/v3-$w-user.txt $L/v3-$w-root.txt | sort > $L/v3-$w-childstate.txt
        $T $S/$w -v -k "no_wakeups_when_idle or sigterm_not_blocked or flooded" qrexec/tests/socket/agent.py > $L/v3-$w-committed.txt 2>&1; echo "$w committed-tests rc=$?"
    done
    ;;
esac
