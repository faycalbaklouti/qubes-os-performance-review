#!/bin/bash
# Bare-metal before/after test of "dummyqbs: grant-share only window backing pixmaps"
# (qubes-gui-agent-linux). Runs on a control machine that reaches dom0 as `ssh root@HOST` (key auth).
# See ../HANDOFF.md for the exact sequence and ../TEST-PLAN.md for the pass/fail criteria.
#
# usage: bm-gui.sh -d root@HOST [options] COMMAND [COMMAND...]
#
# commands ("all" runs preflight create push wincheck ab-private ab-e2e restore collect analyze):
#   preflight   versions, dom0 X driver and session, screenshot tools, template (read-only)
#   create      create or restart the throwaway AppVM (marked perf2bm-throwaway=1, no netvm, fixed memory)
#   push        copy the qube scripts and the drivers into the qube; check sha256 and the gui-agent version
#   wincheck    every window kind with the stock and the patched driver: dom0 pixels, screenshots, grants
#   ab-private  interleaved A/B with the lab method (private Xorg :1 in the qube)
#   ab-e2e      interleaved A/B in the qube's real GUI session, displayed in dom0
#   follow MODE re-attach to a running ab-private or ab-e2e (MODE = private or e2e)
#   restore     remove the bind mount, restart the GUI agent, prove the packaged driver is loaded
#   collect     copy the dom0 and qube logs and screenshots into the results directory
#   analyze     A/B table and verdicts from the collected logs (analyze.py)
#   destroy     remove the throwaway qube and the dom0 scratch directory (run collect first)
#
# options:
#   -d TARGET        dom0 ssh target, e.g. root@192.0.2.10 (or env DOM0)
#   -q QUBE          throwaway qube name (perf2bm-gui-1)
#   -t TEMPLATE      template (fedora-44-xfce)
#   -v VERSION       driver build under drivers/ (default: the qube's installed qubes-gui-agent version)
#   -o DIR           results directory (../results/<dom0 target>; all commands of one test must use the same)
#   --pairs N        stock/patched pairs per workload (3)
#   --seconds S      measurement window (40, as in the lab)
#   --warmup S       wait between starting the workload and measuring (30, as in the lab)
#   --workloads L    comma list of idle,term,gtkimg,browser (all four)
#   --order AB|BA    stock first (AB) or patched first (BA) in each pair (AB)
#   --memory MB      qube memory, no balancing (4000)    --vcpus N   qube vCPUs (2)
set -euo pipefail
KIT=$(cd "$(dirname "$0")" && pwd)
DOM0=${DOM0:-}
QUBE=perf2bm-gui-1
TEMPLATE=fedora-44-xfce
LABEL=red
MEM=4000
VCPUS=2
PAIRS=3
DUR=40
WARMUP=30
WORKLOADS=idle,term,gtkimg,browser
ORDER=AB
VER=$(cat "$KIT/drivers/DEFAULT" 2> /dev/null || true)
VER_SET=0
OUT=
while [ $# -gt 0 ]; do
    case $1 in
        -d) DOM0=$2; shift 2 ;;
        -q) QUBE=$2; shift 2 ;;
        -t) TEMPLATE=$2; shift 2 ;;
        -v) VER=$2; VER_SET=1; shift 2 ;;
        -o) OUT=$2; shift 2 ;;
        --pairs) PAIRS=$2; shift 2 ;;
        --seconds) DUR=$2; shift 2 ;;
        --warmup) WARMUP=$2; shift 2 ;;
        --workloads) WORKLOADS=$2; shift 2 ;;
        --order) ORDER=$2; shift 2 ;;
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
[ -n "$DOM0" ] || die "give the dom0 ssh target with -d root@HOST"
[[ $QUBE =~ ^[A-Za-z][A-Za-z0-9_-]*$ ]] || die "bad qube name $QUBE"
[[ $TEMPLATE =~ ^[A-Za-z][A-Za-z0-9_.-]*$ ]] || die "bad template name $TEMPLATE"
[[ $WORKLOADS =~ ^(idle|term|gtkimg|browser)(,(idle|term|gtkimg|browser))*$ ]] || die "bad workload list $WORKLOADS"
[[ $ORDER =~ ^(AB|BA)$ ]] || die "order must be AB or BA"
for n in "$PAIRS" "$DUR" "$WARMUP" "$MEM" "$VCPUS"; do [[ $n =~ ^[0-9]+$ ]] || die "not a number: $n"; done
OUT=${OUT:-$KIT/../results/${DOM0//[^A-Za-z0-9._-]/_}}
mkdir -p "$OUT"
echo "results: $OUT"
D0=/tmp/perf2bm-d0
SSH=(ssh -o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=10 "$DOM0")

d0() {
    "${SSH[@]}" "$@"
}

d0q() {
    d0 "qvm-run -p --no-gui -u root $QUBE '$*'"
}

record() {
    tee -a "$OUT/$1"
}

push_dom0() {
    tar -C "$KIT/dom0" -cf - . | d0 "mkdir -p $D0/out && tar -C $D0 -xf - && chmod -R a+rX $D0"
}

cmd_preflight() {
    push_dom0
    {
        echo "# control machine: $(hostname) $(date -u +%FT%TZ); kit drivers: $VER"
        cat "$KIT/drivers/$VER/SHA256SUMS" 2> /dev/null || echo "no drivers for $VER under $KIT/drivers"
        if [ -x "$KIT/../build/repoquery.py" ]; then
            echo "# qubes-gui-agent in the R4.3 vm/fc44 repositories (needs internet on this machine):"
            python3 "$KIT/../build/repoquery.py" list qubes-gui-agent || echo "repository query failed"
        fi
        d0 "bash $D0/preflight.sh $QUBE $TEMPLATE"
        if d0 "qvm-check -q --running $QUBE" 2> /dev/null && d0q "test -x /tmp/perf2bm/qube/preflight.sh"; then
            d0q "/tmp/perf2bm/qube/preflight.sh $VER" || echo "QUBE PREFLIGHT FAILED (see above)"
        fi
    } 2>&1 | record preflight.txt
}

cmd_create() {
    push_dom0
    d0 "bash $D0/create-qube.sh $QUBE $TEMPLATE $LABEL $MEM $VCPUS" 2>&1 | record create.txt
}

cmd_push() {
    local installed
    installed=$(d0 "qvm-run -p --no-gui -u root $QUBE 'rpm -q --qf %{VERSION}-%{RELEASE} qubes-gui-agent'")
    [ "$VER_SET" = 1 ] || VER=$installed
    [ "$installed" = "$VER" ] || die "$QUBE has qubes-gui-agent $installed but -v asks for drivers of $VER"
    [ -f "$KIT/drivers/$VER/SHA256SUMS" ] || die "no drivers for $VER: run ../build/build.sh $VER on any Linux host with podman, python3 and zstd, then copy kit/drivers/$VER here"
    tar -C "$KIT" -cf - qube | d0 "qvm-run -p --no-gui -u root $QUBE 'rm -rf /tmp/perf2bm && mkdir -p /tmp/perf2bm && tar -C /tmp/perf2bm -xf -'"
    tar -C "$KIT/drivers/$VER" -cf - . | d0 "qvm-run -p --no-gui -u root $QUBE 'mkdir -p /tmp/perf2bm/drivers && tar -C /tmp/perf2bm/drivers -xf -'"
    d0q "/tmp/perf2bm/qube/preflight.sh $VER" 2>&1 | record preflight-qube.txt
}

cmd_wincheck() {
    push_dom0
    local v
    for v in stock patched; do
        d0 "bash $D0/wincheck.sh $QUBE $v $D0/out/wincheck" 2>&1 | record wincheck.txt
    done
}

follow() {
    local mode=$1
    d0 "for i in \$(seq 60); do [ -s $D0/out/run-ab-$mode.pid ] && break; sleep 1; done; tail -n +1 --pid=\$(cat $D0/out/run-ab-$mode.pid) -F $D0/out/ab-$mode.log" \
        | tee "$OUT/ab-$mode.follow.log"
}

run_ab() {
    local mode=$1
    push_dom0
    d0 "rm -f $D0/out/run-ab-$mode.pid; setsid -f bash $D0/run-ab.sh $mode $QUBE $WORKLOADS $PAIRS $DUR $WARMUP $ORDER > $D0/out/ab-$mode.log 2>&1 < /dev/null"
    follow "$mode"
}

cmd_restore() {
    d0q "/tmp/perf2bm/qube/restore.sh" 2>&1 | record restore.txt
}

cmd_collect() {
    mkdir -p "$OUT/dom0" "$OUT/qube"
    d0 "tar -C $D0/out -cf - ." | tar -C "$OUT/dom0" -xf -
    d0 "qvm-run -p --no-gui -u root $QUBE 'tar -C /tmp/perf2bm/run --exclude=profile -cf - .'" | tar -C "$OUT/qube" -xf -
    cp "$OUT"/dom0/ab-*.log "$OUT/" 2> /dev/null || true
    echo "collected into $OUT"
}

cmd_analyze() {
    python3 "$KIT/analyze.py" "$OUT" | tee "$OUT/RESULTS.md"
}

cmd_destroy() {
    d0 "bash $D0/destroy-qube.sh $QUBE && rm -rf $D0" 2>&1 | record destroy.txt
}

while [ $# -gt 0 ]; do
    c=$1
    shift
    case $c in
        preflight) cmd_preflight ;;
        create) cmd_create ;;
        push) cmd_push ;;
        wincheck) cmd_wincheck ;;
        ab-private) run_ab private ;;
        ab-e2e) run_ab e2e ;;
        follow) follow "${1:?follow needs private or e2e}"; shift ;;
        restore) cmd_restore ;;
        collect) cmd_collect ;;
        analyze) cmd_analyze ;;
        destroy) cmd_destroy ;;
        all)
            cmd_preflight; cmd_create; cmd_push; cmd_wincheck
            run_ab private; run_ab e2e; cmd_restore; cmd_collect; cmd_analyze
            ;;
        *) die "unknown command $c (see --help)" ;;
    esac
done
