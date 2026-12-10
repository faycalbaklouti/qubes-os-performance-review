#!/bin/bash
# usage: func.sh QUBE ARM OUTDIR [REPS]      ARM = stock or patched; REPS = agent restarts under a pointer flood (3)
# Functional checks of one arm in a fresh QUBE, one "FUNC check=... arm=... result=..." line each (OUTDIR/func.txt):
#   window create, content (colour), resize and move from the qube and from dom0, close from dom0 and from the qube;
#   tray icon docked and removed; clipboard both ways, 20 bytes and 60000 bytes (the paste is bigger than the
#   4096-byte ring); a pointer burst and a 60000-byte paste while the qube is paused (ring full, data queued in
#   qubes-guid; uprobes show which library path ran); the agent killed while the ring is full; the agent restarted
#   under a pointer flood, REPS times (stock exits in write_data(), the patch restarts instead); qube shutdown under
#   a pointer flood. dom0's clipboard files are backed up first and put back at the end.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
QUBE=$1
ARM=$2
OUT=$3
REPS=${4:-3}
require_throwaway "$QUBE"
mkdir -p "$OUT"
x_session
CB=/run/qubes/qubes-clipboard.bin
BK=$OUT/clipboard-backup-$ARM
UP=no
LAUNCHES=0
PAUSED=no
FLOOD=
echo $$ > "$OUT/func-$ARM.pid"

cleanup() {
    if [ -n "$FLOOD" ]; then kill "$FLOOD" 2> /dev/null || true; fi
    if [ "$PAUSED" = yes ]; then qvm-unpause "$QUBE" 2> /dev/null || true; fi
    if [ "$UP" = yes ]; then bash "$D0/uprobes.sh" teardown || true; fi
    if [ -d "$BK" ]; then
        rm -f "$CB" "$CB".source "$CB".xevent "$CB".metadata
        find "$BK" -mindepth 1 -maxdepth 1 -type f -exec cp -a -t /run/qubes/ {} + || echo "CLIPBOARD WARNING: could not put the backup back"
        echo "CLIPBOARD files put back: $(stat -c '%n:%s' /run/qubes/qubes-clipboard.bin* 2> /dev/null | tr '\n' ' ')"
    fi
    rm -f "$OUT/func-$ARM.pid"
}
trap cleanup EXIT

res() {
    echo "FUNC check=$1 arm=$ARM result=$2 ${*:3}" | tee -a "$OUT/func.txt" >&2
}

xq() {
    xrun python3 "$D0/xq.py" "$@"
}

dom0clip() {
    echo "bytes=$(stat -c %s "$CB" 2> /dev/null || echo -) sha256=$(sha256sum < "$CB" 2> /dev/null | cut -c1-16) source=$(cat "$CB.source" 2> /dev/null || echo -)"
}

guid_ok() {
    [ -n "${PID:-}" ] && kill -0 "$PID" 2> /dev/null && [ "$(arm_of_pid "$PID")" = "$ARM" ]
}

connected() {
    [ "$(guid_pid_of_xid "$XID" 2> /dev/null)" = "$PID" ] && kill -0 "$PID" 2> /dev/null
}

launch() {
    LAUNCHES=$((LAUNCHES + 1))
    if [ -f "/var/log/qubes/guid.$QUBE.log" ]; then cp "/var/log/qubes/guid.$QUBE.log" "$OUT/guid-f-$ARM-before-launch$LAUNCHES.log"; fi
    bash "$D0/launch.sh" "$QUBE" "$ARM" "$OUT" "f-$ARM-$LAUNCHES"
    # shellcheck source=/dev/null
    . "$OUT/launch-f-$ARM-$LAUNCHES.env"
    qrun "$QUBE" "$QQ/apps.sh session 120"
    if [ "$UP" = yes ] && ! bash "$D0/uprobes.sh" setup "$PID" > "$OUT/uprobes-setup-$ARM-$LAUNCHES.txt" 2>&1; then
        UP=no
        res uprobes-setup INFO "failed, continuing without uprobes: $(tail -3 "$OUT/uprobes-setup-$ARM-$LAUNCHES.txt" | tr '\n' ' ')"
        bash "$D0/uprobes.sh" teardown > /dev/null 2>&1 || true
    fi
}

ensure_guid() {
    guid_ok || launch
}

num() {
    if [[ $1 =~ ^[0-9]+$ ]]; then echo "$1"; else echo 0; fi
}

up_start() {
    if [ "$UP" = yes ]; then bash "$D0/uprobes.sh" start; fi
}

up_stop() {
    if [ "$UP" = yes ]; then bash "$D0/uprobes.sh" stop "$OUT/uprobes-$1-$ARM.txt"; else echo "UPROBES unavailable"; fi
}

evwin() {
    qrun "$QUBE" "$QQ/apps.sh evwin $1 ${2:-480x320}" > /dev/null
    xq wait "$QUBE" "perf2bm-guid-$1" present 30
}

evget() {
    qrun "$QUBE" "$QQ/apps.sh evstate $1" | jget "${@:2}"
}

geom_is() {
    xq find "$QUBE" "$1" | grep -q " w=$2 h=$3 "
}

conf_is() {
    [ "$(evget "$1" conf 2)" = "$2" ] && [ "$(evget "$1" conf 3)" = "$3" ]
}

pos_of() {
    xq find "$QUBE" "$1" | sed -n 's/.* x=\(-*[0-9]*\) y=\(-*[0-9]*\) .*/\1,\2/p'
}

pos_changed() {
    [ "$(pos_of "$1")" != "$2" ]
}

qpos_changed() {
    [ "$(evget "$1" conf 0),$(evget "$1" conf 1)" != "$2" ]
}

log_offset() {
    stat -c %s "/var/log/qubes/guid.$QUBE.log" 2> /dev/null || echo 0
}

new_log() {
    tail -c +"$(($1 + 1))" "/var/log/qubes/guid.$QUBE.log" 2> /dev/null | tr '\n' '|' | cut -c1-400
}

outcome() {
    if connected; then
        echo "restarted pid=$PID arm=$(arm_of_pid "$PID") connected=yes"
    elif kill -0 "$PID" 2> /dev/null; then
        echo "alive-not-connected pid=$PID arm=$(arm_of_pid "$PID")"
    else
        echo "exited pid=$PID"
    fi
}

clip_text() {
    if [ "$1" = small ]; then
        printf 'perf2bm-guid-%s' "$(date +%s%N)"
    else
        head -c 45000 /dev/urandom | base64 -w 76 | head -c 60000
    fi
}

copy_from_qube() {
    local size=$1 f=$OUT/clip-$1-$ARM.txt want
    clip_text "$size" > "$f"
    want=$(sha256sum < "$f" | cut -c1-16)
    qrun_stdin "$QUBE" "cat > $QQ/run/clip-src.txt" < "$f"
    qrun "$QUBE" "$QQ/apps.sh clipset $QQ/run/clip-src.txt 120" > /dev/null || true
    xq activate "$QUBE" perf2bm-guid-fnc > /dev/null || true
    xq chord Control_L+Shift_L+c > /dev/null || true
    if poll_for 10 bash -c "[ \"\$(sha256sum < $CB 2> /dev/null | cut -c1-16)\" = $want ]"; then
        res "copy-qube-to-dom0-$size" PASS "bytes=$(stat -c %s "$f") $(dom0clip)"
    else
        res "copy-qube-to-dom0-$size" FAIL "want sha256=$want, dom0 has $(dom0clip)"
    fi
    qrun "$QUBE" "pkill -f 'clip.py set' || true" > /dev/null
    echo "$want"
}

dom0_clip_set() {
    local f=$OUT/clip-$1-dom0-$ARM.txt size
    clip_text "$1" > "$f"
    size=$(stat -c %s "$f")
    runuser -u "$XUSER" -- flock /run/qubes/appviewer.lock bash "$D0/clipset.sh" "$CB" "$size" < "$f"
    sha256sum < "$f" | cut -c1-16
}

paste_into_qube() {
    xq activate "$QUBE" perf2bm-guid-fnc > /dev/null || true
    xq chord Control_L+Shift_L+v > /dev/null || true
}

check_qube_clip() {
    local name=$1 want=$2 got='' _
    for _ in $(seq 20); do
        got=$(qrun "$QUBE" "$QQ/apps.sh clipget $QQ/run/clip-got.txt" 2>&1 || true)
        if grep -q "sha256=$want" <<< "$got"; then break; fi
        sleep 0.5
    done
    if grep -q "sha256=$want" <<< "$got"; then
        res "$name" PASS "$got; dom0 after paste: $(dom0clip)"
    else
        res "$name" FAIL "want sha256=$want..., qube: $got"
    fi
}

log "FUNC arm=$ARM qube=$QUBE reps=$REPS"
start_fresh "$QUBE" > /dev/null
qpush "$QUBE"
if bash "$D0/uprobes.sh" check; then UP=yes; fi
launch
res launch PASS "pid=$PID xid=$XID irqs=[$IRQS] argv=$ARGV_CHECK config=$CONF_CHECK env=$ENV_CHECK creds=$CREDS_CHECK uprobes=$UP"

T=perf2bm-guid-fn1
if w=$(evwin fn1); then res window-create PASS "$w"; else res window-create FAIL "no dom0 window with title $T"; fi
c=$(xq colours "$QUBE" "$T" 2>&1 || true)
if grep -q 'top=cc8800' <<< "$c"; then res window-content PASS "$c"; else res window-content FAIL "$c (the window paints cc8800)"; fi
qrun "$QUBE" "$QQ/apps.sh evcmd fn1 resize 640 400" || true
if poll_for 10 geom_is "$T" 640 400; then res resize-from-qube PASS "$(xq find "$QUBE" "$T")"; else res resize-from-qube FAIL "$(xq find "$QUBE" "$T" 2>&1)"; fi
p0=$(pos_of "$T" || true)
qrun "$QUBE" "$QQ/apps.sh evcmd fn1 move 300 200" || true
if poll_for 10 pos_changed "$T" "$p0"; then res move-from-qube PASS "dom0 position $p0 -> $(pos_of "$T")"; else res move-from-qube FAIL "dom0 position stayed $p0"; fi
xq configure "$QUBE" "$T" - - 560 360 > /dev/null || true
if poll_for 10 conf_is fn1 560 360; then res resize-from-dom0 PASS "qube window conf=$(evget fn1 conf)"; else res resize-from-dom0 FAIL "qube window conf=$(evget fn1 conf)"; fi
q0="$(evget fn1 conf 0 || true),$(evget fn1 conf 1 || true)"
xq configure "$QUBE" "$T" 200 150 - - > /dev/null || true
if poll_for 10 qpos_changed fn1 "$q0"; then res move-from-dom0 PASS "qube window position $q0 -> $(evget fn1 conf 0),$(evget fn1 conf 1)"; else res move-from-dom0 FAIL "qube window position stayed $q0"; fi
xq close "$QUBE" "$T" > /dev/null || true
if xq wait "$QUBE" "$T" absent 10 > /dev/null && [ "$(evget fn1 delete)" = 1 ]; then
    res close-from-dom0 PASS "the qube window got delete-event and its dom0 window is gone"
else
    res close-from-dom0 FAIL "delete=$(evget fn1 delete) dom0: $(xq find "$QUBE" "$T" 2>&1)"
fi
evwin fn2 > /dev/null || true
qrun "$QUBE" "$QQ/apps.sh evcmd fn2 quit" || true
if xq wait "$QUBE" perf2bm-guid-fn2 absent 10 > /dev/null; then res close-from-qube PASS "dom0 window gone"; else res close-from-qube FAIL "dom0 window still there"; fi

qrun "$QUBE" "$QQ/apps.sh tray start" > /dev/null
if t=$(poll_for 20 xq tray "$QUBE" > /dev/null && xq tray "$QUBE"); then res tray-icon PASS "$(tr '\n' ' ' <<< "$t")"; else res tray-icon FAIL "no docked tray window of $QUBE"; fi
qrun "$QUBE" "$QQ/apps.sh tray stop" > /dev/null
if poll_for 10 bash -c "! runuser -u $XUSER -- env DISPLAY=$XDISPLAY XAUTHORITY=$XAUTH python3 $D0/xq.py tray $QUBE > /dev/null 2>&1"; then
    res tray-remove PASS "tray window gone"
else
    res tray-remove FAIL "tray window still docked"
fi

mkdir -p "$BK"
cp -a "$CB" "$CB".source "$CB".xevent "$CB".metadata "$BK"/ 2> /dev/null || true
echo "CLIPBOARD backup: $(find "$BK" -mindepth 1 -printf '%f ')"
evwin fnc > /dev/null || true
copy_from_qube small > /dev/null
copy_from_qube big > /dev/null
want=$(dom0_clip_set small)
paste_into_qube
check_qube_clip paste-dom0-to-qube-small "$want"
want=$(dom0_clip_set big)
up_start
paste_into_qube
check_qube_clip paste-dom0-to-qube-big "$want"
res uprobes-paste-big INFO "$(up_stop paste-big || true)"

evwin fnp > /dev/null || true
m0=$(num "$(evget fnp motion || true)")
up_start || true
qvm-pause "$QUBE"
PAUSED=yes
s=$(xq motion "$QUBE" perf2bm-guid-fnp 2000 500 || true)
sleep 2
qvm-unpause "$QUBE"
PAUSED=no
last=-1
for _ in $(seq 60); do
    m=$(num "$(evget fnp motion || true)")
    [ "$m" -ge $((m0 + 2000)) ] && break
    [ "$m" = "$last" ] && break
    last=$m
    sleep 0.5
done
u=$(up_stop pause-burst || true)
m1=$(num "$(evget fnp motion || true)")
got=$((m1 - m0))
drain=$(qrun "$QUBE" "tail -n $got $QQ/run/ev-fnp/motion.log" | awk 'NR == 1 {f = $1; p = $1} {if ($1 - p > g) g = $1 - p; p = $1} END {printf "drain_ms=%.0f max_gap_ms=%.0f", (p - f) * 1000, g * 1000}')
if ! guid_ok; then
    res pause-burst FAIL "qubes-guid gone: $(outcome)"
elif [ "$got" -ge 2000 ]; then
    res pause-burst PASS "sent=2000 received=$got (nothing lost) $drain; $s; $u"
else
    res pause-burst CHECK "sent=2000 received=$got (the qube's input path may drop motion; compare arms) $drain; $s; $u"
fi

want=$(dom0_clip_set big)
qvm-pause "$QUBE"
PAUSED=yes
up_start || true
paste_into_qube
sleep 2
u=$(up_stop pause-paste || true)
qvm-unpause "$QUBE"
PAUSED=no
check_qube_clip pause-paste-big "$want"
res uprobes-pause-paste INFO "$u"

evwin fnk > /dev/null || true
off=$(log_offset)
qrun "$QUBE" "$QQ/agent.sh stop" > /dev/null || true
s=$(xq motion "$QUBE" perf2bm-guid-fnk 400 500 || true)
sleep 1
qrun "$QUBE" "$QQ/agent.sh kill" > /dev/null || true
sleep 3
o1=$(outcome)
qrun "$QUBE" "$QQ/agent.sh restart" > /dev/null || true
poll_for 30 connected || true
res agent-kill-ring-full INFO "after the kill: $o1; after the agent restart: $(outcome); $s; guid log: $(new_log "$off")"
ensure_guid
if evwin fnk2 > /dev/null; then res window-after-agent-restart PASS "$(xq find "$QUBE" perf2bm-guid-fnk2)"; else res window-after-agent-restart FAIL "no window"; fi

for r in $(seq 1 "$REPS"); do
    ensure_guid
    evwin "fnr$r" > /dev/null || true
    off=$(log_offset)
    xq motion "$QUBE" "perf2bm-guid-fnr$r" 60000 10000 > "$OUT/flood-r$r-$ARM.txt" 2>&1 &
    FLOOD=$!
    sleep 1
    qrun "$QUBE" "$QQ/agent.sh restart" > /dev/null || true
    wait "$FLOOD" || true
    FLOOD=
    poll_for 20 connected || true
    res "agent-restart-flood-r$r" INFO "$(outcome); flood: $(tail -1 "$OUT/flood-r$r-$ARM.txt"); guid log: $(new_log "$off")"
done

ensure_guid
evwin fns > /dev/null || true
qrun "$QUBE" "$QQ/apps.sh term start" > /dev/null || true
off=$(log_offset)
xq motion "$QUBE" perf2bm-guid-fns 60000 10000 > "$OUT/flood-shutdown-$ARM.txt" 2>&1 &
FLOOD=$!
sleep 1
t0=$SECONDS
qvm-shutdown --wait --timeout 120 "$QUBE"
wait "$FLOOD" || true
FLOOD=
if poll_for 30 bash -c "! kill -0 $PID 2> /dev/null"; then gone="qubes-guid gone $((SECONDS - t0)) s after the shutdown began"; else gone="qubes-guid $PID STILL RUNS"; fi
left=$(xq list "$QUBE" 2> /dev/null | grep -c '^WIN' || true)
res shutdown-flood INFO "$gone; dom0 windows of $QUBE left: $left; alive flag: $([ -e "/run/qubes/guid-running.$XID" ] && echo present || echo gone); guid log: $(new_log "$off")"
cp "/var/log/qubes/guid.$QUBE.log" "$OUT/guid-f-$ARM-last.log" 2> /dev/null || true
log "FUNC-END arm=$ARM"
