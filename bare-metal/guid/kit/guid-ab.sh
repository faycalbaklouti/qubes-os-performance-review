#!/bin/bash
# Bare-metal A/B kit for the qubes-gui-daemon change "gui-common: ask for vchan read events only when the ring is
# full": the stock and the patched qubes-guid, both rebuilt from the signed v4.3.20 SRPM, launched by hand in dom0 for
# a throwaway qube. Runs on the AWS lab host (or any control machine) and drives dom0 as root over ssh.
# ../HANDOFF.md has the sequence and timing, ../TEST-PLAN.md what each step proves.
#
# usage: guid-ab.sh [options] COMMAND [COMMAND...]
#   preflight  push the kit to dom0; read-only facts (versions, binary match, tools, uprobes, session, screen saver)
#   install    mount the tmpfs /run/perf2bm-guid in dom0 and install the stock, patched and distro binaries there
#   create     create the throwaway qube (perf2bm-throwaway=1, no network, fixed memory; left halted)
#   capture    start it once the normal way, record the stock daemon's argv, config, environment and credentials,
#              shut it down and turn its gui feature off
#   ssoff      record the dom0 screen saver, deactivate it, keep it off, prove the screen shows content
#   ab         interleaved A/B counts (dom0 ab.sh, detached; followed here; `follow ab` re-attaches)
#   func       functional checks of stock, then patched (dom0 func.sh, detached; followed here)
#   follow J   re-attach to a detached job (ab, func-stock, func-patched)
#   collect    copy dom0's results into the results directory
#   restore    stop kit daemons, remove probes, the qube, the tmpfs and the qube's logs, put the screen saver back,
#              print the proof
#   analyze    tables and verdicts from the collected results -> RESULTS-DIR/RESULTS-draft.md
#   cleanup    remove /tmp/perf2bm-guid from dom0 (run collect first) and show nothing of the kit is left
#   all        preflight install create capture ssoff ab func collect restore collect analyze cleanup
#              (if a step after install fails: collect, restore, collect)
# options:
#   -F FILE      ssh config (kit/ssh_config)               -d TARGET    dom0 ssh target (perf2bm-dom0)
#   -q QUBE      throwaway qube (perf2bm-guid-1)           -t TEMPLATE  template (fedora-44-xfce)
#   -v VR        binaries under bins/ (bins/DEFAULT)       -o DIR       results directory (../results/run-<UTC time>)
#   --pairs N    stock/patched pairs (3)                   --order O    alt, AB or BA (alt)
#   --loads L    idle,motion,motionfast,keys,term          --reps N     agent restarts under a flood, per arm (3)
#   --memory MB  qube memory (4000)                        --vcpus N    qube vCPUs (2)
set -euo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
SSHCFG=$KIT/ssh_config
DOM0=perf2bm-dom0
QUBE=perf2bm-guid-1
TEMPLATE=fedora-44-xfce
VR=$(cat "$KIT/bins/DEFAULT" 2> /dev/null || true)
OUT=
PAIRS=3
ORDER=alt
LOADS=idle,motion,motionfast,keys,term
REPS=3
MEM=4000
VCPUS=2
while [ $# -gt 0 ]; do
    case $1 in
        -F) SSHCFG=$2; shift 2 ;;
        -d) DOM0=$2; shift 2 ;;
        -q) QUBE=$2; shift 2 ;;
        -t) TEMPLATE=$2; shift 2 ;;
        -v) VR=$2; shift 2 ;;
        -o) OUT=$2; shift 2 ;;
        --pairs) PAIRS=$2; shift 2 ;;
        --order) ORDER=$2; shift 2 ;;
        --loads) LOADS=$2; shift 2 ;;
        --reps) REPS=$2; shift 2 ;;
        --memory) MEM=$2; shift 2 ;;
        --vcpus) VCPUS=$2; shift 2 ;;
        -h | --help) sed -n '2,/^set -euo/p' "$0" | sed -e '$d' -e 's/^# \{0,1\}//'; exit 0 ;;
        -*) echo "unknown option $1 (see --help)" >&2; exit 2 ;;
        *) break ;;
    esac
done
die() {
    echo "ERROR: $*" >&2
    exit 1
}
[ $# -gt 0 ] || die "no command (see --help)"
[[ $QUBE =~ ^perf2bm-[A-Za-z0-9_-]+$ ]] || die "the throwaway qube name must start with perf2bm- ($QUBE)"
[[ $TEMPLATE =~ ^[A-Za-z][A-Za-z0-9_.-]*$ ]] || die "bad template name $TEMPLATE"
[[ $ORDER =~ ^(alt|AB|BA)$ ]] || die "--order must be alt, AB or BA"
[[ $LOADS =~ ^(idle|motion|motionfast|keys|term)(,(idle|motion|motionfast|keys|term))*$ ]] || die "bad --loads $LOADS"
for n in "$PAIRS" "$REPS" "$MEM" "$VCPUS"; do [[ $n =~ ^[0-9]+$ ]] || die "not a number: $n"; done
if [ -z "$VR" ] || [ ! -s "$KIT/bins/$VR/SHA256SUMS" ]; then die "no binaries under $KIT/bins/${VR:-<none>} (build/build.sh makes them)"; fi
(cd "$KIT/bins/$VR" && sha256sum -c --quiet SHA256SUMS) || die "kit binaries do not match $KIT/bins/$VR/SHA256SUMS"
OUT=${OUT:-$KIT/../results/run-$(date -u +%Y%m%dT%H%M%SZ)}
mkdir -p "$OUT"
echo "results: $OUT"
D0=/tmp/perf2bm-guid
SSH=(ssh -F "$SSHCFG" -o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=10 "$DOM0")

d0() {
    "${SSH[@]}" "$@"
}

record() {
    tee -a "$OUT/$1"
}

push_kit() {
    d0 "mkdir -p $D0/out && chmod 755 $D0"
    tar -C "$KIT/dom0" -cf - . | d0 "tar -C $D0 -xf -"
    tar -C "$KIT/qube" -cf - . | d0 "rm -rf $D0/qube && mkdir -p $D0/qube && tar -C $D0/qube -xf -"
    tar -C "$KIT/bins/$VR" -cf - . | d0 "rm -rf $D0/bins && mkdir -p $D0/bins && tar -C $D0/bins -xf - && chmod -R a+rX $D0/*.sh $D0/*.py $D0/qube $D0/bins"
}

job() {
    local name=$1
    shift
    d0 "bash $D0/detach.sh start $name $*" | record "$name.txt"
    d0 "bash $D0/detach.sh follow $name" | record "$name.txt"
}

cmd_preflight() {
    push_kit
    {
        echo "# control machine $(hostname) $(date -u +%FT%TZ); kit binaries $VR:"
        sed 's/^/#   /' "$KIT/bins/$VR/SHA256SUMS"
        d0 "bash $D0/preflight.sh $QUBE $TEMPLATE"
        d0 "bash $D0/uprobes.sh check" || true
    } 2>&1 | record preflight.txt
}

cmd_install() {
    d0 "bash $D0/install-bins.sh install" 2>&1 | record install.txt
}

cmd_create() {
    d0 "bash $D0/create-qube.sh $QUBE $TEMPLATE red $MEM $VCPUS" 2>&1 | record create.txt
}

cmd_capture() {
    d0 "bash $D0/capture.sh $QUBE $D0/out/capture" 2>&1 | record capture.txt
}

cmd_ssoff() {
    d0 "bash $D0/screensaver.sh off" 2>&1 | record screensaver.txt
}

cmd_ab() {
    job ab bash "$D0/ab.sh" "$QUBE" "$PAIRS" "$ORDER" "$LOADS" "$D0/out/ab"
}

cmd_func() {
    job func-stock bash "$D0/func.sh" "$QUBE" stock "$D0/out/func" "$REPS"
    job func-patched bash "$D0/func.sh" "$QUBE" patched "$D0/out/func" "$REPS"
}

cmd_collect() {
    mkdir -p "$OUT/dom0"
    d0 "tar -C $D0/out -cf - ." | tar -C "$OUT/dom0" -xf -
    echo "collected $(find "$OUT/dom0" -type f | wc -l) files into $OUT/dom0"
}

cmd_restore() {
    d0 "bash $D0/restore.sh $QUBE $D0/out" 2>&1 | record restore.txt
}

cmd_analyze() {
    python3 "$KIT/analyze.py" "$OUT" > "$OUT/RESULTS-draft.md"
    echo "wrote $OUT/RESULTS-draft.md"
    grep -E '^(## |VERDICT|CLAIM)' "$OUT/RESULTS-draft.md" || true
}

cmd_cleanup() {
    d0 "rm -rf $D0; echo \"kit directory: \$(ls -d $D0 2> /dev/null || echo removed); perf2bm entries in /tmp and /run: \$(ls -d /tmp/perf2bm* /run/perf2bm* 2> /dev/null | wc -l)\"" 2>&1 | record cleanup.txt
}

on_failure() {
    local rc=$?
    trap - EXIT
    if [ "$rc" != 0 ]; then
        echo "A STEP FAILED (exit $rc): collecting and restoring dom0" >&2
        cmd_collect || true
        cmd_restore || true
        cmd_collect || true
    fi
    exit "$rc"
}

while [ $# -gt 0 ]; do
    c=$1
    shift
    case $c in
        preflight) cmd_preflight ;;
        install) cmd_install ;;
        create) cmd_create ;;
        capture) cmd_capture ;;
        ssoff) cmd_ssoff ;;
        ab) cmd_ab ;;
        func) cmd_func ;;
        follow)
            d0 "bash $D0/detach.sh follow ${1:?follow needs a job name}" | record "$1.txt"
            shift
            ;;
        collect) cmd_collect ;;
        restore) cmd_restore ;;
        analyze) cmd_analyze ;;
        cleanup) cmd_cleanup ;;
        all)
            cmd_preflight
            cmd_install
            trap on_failure EXIT
            cmd_create
            cmd_capture
            cmd_ssoff
            cmd_ab
            cmd_func
            cmd_collect
            cmd_restore
            cmd_collect
            trap - EXIT
            cmd_analyze
            cmd_cleanup
            ;;
        *) die "unknown command $c (see --help)" ;;
    esac
done
