#!/bin/bash
# usage: launch.sh QUBE ARM OUTDIR TAG          ARM = stock, patched or distro (from /run/perf2bm-guid)
# Starts qubes-guid ARM for the running QUBE, whose gui feature is off. A private mount namespace bind-mounts
# the arm over /usr/bin/qubes-guid, so restart_guid()'s execv("/usr/bin/qubes-guid") keeps the arm; the rest of
# dom0 still sees the packaged binary, and the namespace ends with the daemon. launch.py runs qvm-start-daemon's
# own start_gui_for_vm() as the desktop user with the watcher's environment. The result is checked against the
# stock daemon recorded by capture.sh (argv, -C config, environment, credentials) and written to
# OUTDIR/launch-TAG.env and launch-TAG.txt.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
ARM=$2
OUT=$3
TAG=$4
CAP=$OUTD/capture
require_throwaway "$QUBE"
mkdir -p "$OUT"
gui_feature_off "$QUBE" || die "the gui feature of $QUBE is not off (run capture first): the watcher would start the stock daemon too"
qvm-check -q --running "$QUBE" || die "$QUBE is not running"
x_session
WPID=$(watcher_pid)
[ -n "$WPID" ] || die "qvm-start-daemon --watch is not running: no environment and cgroup to copy"
xid=$(qube_xid "$QUBE")
[ ! -e "/run/qubes/guid-running.$xid" ] || die "a qubes-guid already runs for $QUBE (pid $(guid_pid_of_xid "$xid"))"
bin=$BINDIR/qubes-guid.$ARM
[ -x "$bin" ] || die "$bin is missing (run install-bins.sh install)"
want=$(awk -v f="qubes-guid.$ARM" '$2 == f {print $1}' "$BINDIR/SHA256SUMS")
kde=0
if tr '\0' ' ' < "/proc/$WPID/cmdline" | grep -q -- ' --kde'; then kde=1; fi
before=$(irqs_named evtchn:qubes-guid)
t0=$(date +%s.%N)
lrc=0
timeout 180 bash "$D0/nslaunch.sh" "$bin" "$XUSER" "$WPID" /usr/bin/python3 "$D0/launch.py" "$QUBE" "$kde" > "$OUT/launch-$TAG.out" 2>&1 || lrc=$?
[ "$lrc" = 0 ] || die "launch.py failed (exit $lrc; 124 = no connection to the agent within 180 s): $(tail -5 "$OUT/launch-$TAG.out" | tr '\n' ' ')"
wait_for 60 "guid-running.$xid" test -s "/run/qubes/guid-running.$xid"
pid=$(guid_pid_of_xid "$xid")
t1=$(date +%s.%N)
sha=$(sha256sum < "/proc/$pid/exe" | cut -c1-64)
[ "$sha" = "$want" ] || die "pid $pid runs $sha, not the $ARM arm ($want)"
arm_seen=$(arm_of_pid "$pid")
ns_bind=$(grep ' /usr/bin/qubes-guid ' "/proc/$pid/mountinfo" | awk '{print $4 " on " $5 " " $6}' || true)
root_bind=$(grep -c ' /usr/bin/qubes-guid ' /proc/1/mountinfo || true)
irqs=$(comm -13 <(echo "$before") <(irqs_named evtchn:qubes-guid) | tr '\n' ' ' | sed 's/ $//')
cg=$(awk -F: '$1 == "0" {print $3}' "/proc/$WPID/cgroup")
moved=no
if [ -n "$cg" ] && echo "$pid" > "/sys/fs/cgroup$cg/cgroup.procs" 2> /dev/null; then moved=yes; fi
norm_argv() {
    awk -v x="$2" 'prev == "-d" && $0 == x {$0 = "XID"} prev == "-C" {sub("\\." x "$", ".XID")} {print; prev = $0}' "$1"
}
check() {
    if "$@" > /dev/null 2>&1; then echo MATCH; else echo DIFF; fi
}
tr '\0' '\n' < "/proc/$pid/cmdline" > "$OUT/argv-$TAG.txt"
tr '\0' '\n' < "/proc/$pid/environ" | sort > "$OUT/environ-$TAG.txt"
cp "/run/qubes/guid-conf.$xid" "$OUT/guid-conf-$TAG.txt"
grep -E '^(Uid|Gid|Groups|CapEff|NoNewPrivs):' "/proc/$pid/status" > "$OUT/creds-$TAG.txt"
if [ -s "$CAP/stock-argv.txt" ]; then
    sxid=$(cat "$CAP/stock-xid.txt")
    argv_check=$(check diff <(norm_argv "$CAP/stock-argv.txt" "$sxid") <(norm_argv "$OUT/argv-$TAG.txt" "$xid"))
    conf_check=$(check cmp "$CAP/stock-guid-conf.txt" "$OUT/guid-conf-$TAG.txt")
    env_check=$(check cmp "$CAP/stock-environ.txt" "$OUT/environ-$TAG.txt")
    creds_check=$(check cmp "$CAP/stock-creds.txt" "$OUT/creds-$TAG.txt")
else
    argv_check=no-capture conf_check=no-capture env_check=no-capture creds_check=no-capture
fi
cat > "$OUT/launch-$TAG.env" << EOF
QUBE=$QUBE
XID=$xid
ARM=$ARM
PID=$pid
IRQS="$irqs"
EXE_SHA256=$sha
ARM_SEEN=$arm_seen
ARGV_CHECK=$argv_check
CONF_CHECK=$conf_check
ENV_CHECK=$env_check
CREDS_CHECK=$creds_check
CGROUP_MOVED=$moved
CGROUP="$cg"
NS_BIND="$ns_bind"
ROOT_NS_BINDS=$root_bind
CONNECT_SECONDS=$(echo "$t1 - $t0" | bc 2> /dev/null || echo na)
EOF
{
    echo "LAUNCHED tag=$TAG qube=$QUBE xid=$xid arm=$ARM pid=$pid exe_sha256=${sha:0:16} marker=$arm_seen irqs=[$irqs]"
    echo "  checks against the stock daemon: argv=$argv_check config=$conf_check environment=$env_check credentials=$creds_check"
    echo "  namespace bind: $ns_bind; bind mounts on /usr/bin/qubes-guid in dom0's own namespace: $root_bind; cgroup moved to the watcher's ($cg): $moved"
    sed 's/^/  /' "$OUT/launch-$TAG.out"
} | tee "$OUT/launch-$TAG.txt"
[ -n "$irqs" ] || die "no new evtchn:qubes-guid interrupt line appeared for pid $pid"
[ "$(echo "$irqs" | wc -w)" = 1 ] || echo "WARNING: $(echo "$irqs" | wc -w) new evtchn:qubes-guid lines ($irqs); counts use all of them"
[ "$root_bind" = 0 ] || die "a bind mount on /usr/bin/qubes-guid is visible in dom0's own mount namespace"
