#!/bin/bash
# usage: uprobes.sh check | setup PID | start | stop OUTFILE | teardown
# Counts the calls one qubes-guid process makes into the vchan libraries, with uprobes (tracefs; nothing is
# installed): libvchan_buffer_space (return value), libvchan_write (size and return value), libvchan_set_blocking,
# libvchan_wait (one per poll() wakeup that reported the event channel) and libxenvchan_write (return value). The
# probes are group perf2bmguid, record only into tracing instance perf2bmguid, are filtered to PID, are enabled
# only between start and stop, and teardown removes them; a reboot removes them too.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
T=/sys/kernel/tracing
[ -d "$T/events" ] || T=/sys/kernel/debug/tracing
I=$T/instances/perf2bmguid
GRP=perf2bmguid

remove_probes() {
    if [ -d "$I" ]; then
        echo 0 > "$I/events/$GRP/enable" 2> /dev/null || true
        rmdir "$I"
    fi
    sed -n "s|^[pr]:$GRP/\([^ ]*\) .*|\1|p" "$T/uprobe_events" | while read -r e; do
        echo "-:$GRP/$e" >> "$T/uprobe_events"
    done
}

offset() {
    awk -v s="$2" '$1 == s && $2 ~ /^0x/ {print $2}' <<< "$1"
}

case ${1:-} in
    check)
        if [ -w "$T/uprobe_events" ] && [ -d "$T/instances" ]; then
            echo "UPROBES available: $T (kernel $(uname -r): $(grep -h -E '^CONFIG_UPROBE_EVENTS=' "/boot/config-$(uname -r)" 2> /dev/null || echo 'config not found'))"
        else
            echo "UPROBES unavailable: no writable $T/uprobe_events or no instances directory"
            exit 1
        fi
        ;;
    setup)
        pid=$2
        libv=$(awk '$6 ~ /\/libvchan-xen\.so/ {print $6; exit}' "/proc/$pid/maps")
        libx=$(awk '$6 ~ /\/libxenvchan\.so/ {print $6; exit}' "/proc/$pid/maps")
        if [ -z "$libv" ] || [ -z "$libx" ]; then die "pid $pid does not map libvchan-xen and libxenvchan"; fi
        ov=$(python3 "$D0/elfinfo.py" symoff "$libv" libvchan_write libvchan_buffer_space libvchan_set_blocking libvchan_wait)
        ox=$(python3 "$D0/elfinfo.py" symoff "$libx" libxenvchan_write)
        remove_probes
        echo "p:$GRP/vwrite $libv:$(offset "$ov" libvchan_write) size=%dx:u64" >> "$T/uprobe_events"
        echo "r:$GRP/vwrite_ret $libv:$(offset "$ov" libvchan_write) ret=\$retval:s32" >> "$T/uprobe_events"
        echo "r:$GRP/vspace_ret $libv:$(offset "$ov" libvchan_buffer_space) ret=\$retval:s32" >> "$T/uprobe_events"
        echo "p:$GRP/vblocking $libv:$(offset "$ov" libvchan_set_blocking) blocking=%si:u8" >> "$T/uprobe_events"
        echo "p:$GRP/vwait $libv:$(offset "$ov" libvchan_wait)" >> "$T/uprobe_events"
        echo "r:$GRP/xwrite_ret $libx:$(offset "$ox" libxenvchan_write) ret=\$retval:s32" >> "$T/uprobe_events"
        mkdir -p "$I"
        echo "common_pid == $pid" > "$I/events/$GRP/filter"
        echo 0 > "$I/events/$GRP/enable"
        printf 'PID=%s\nLIBV=%s\nLIBX=%s\n' "$pid" "$libv" "$libx" > "$OUTD/uprobes.env"
        echo "UPROBES set up for pid $pid: $libv ($(sha256sum < "$libv" | cut -c1-16)), $libx ($(sha256sum < "$libx" | cut -c1-16))"
        grep "^[pr]:$GRP/" "$T/uprobe_events" | sed 's/^/  /'
        ;;
    start)
        echo > "$I/trace"
        echo 1 > "$I/events/$GRP/enable"
        echo 1 > "$I/tracing_on"
        ;;
    stop)
        echo 0 > "$I/events/$GRP/enable"
        cat "$I/trace" > "$2"
        echo > "$I/trace"
        awk '
            / vwrite: / {match($0, /size=([0-9]+)/, m); pending = m[1]; nw++}
            / vwrite_ret: / {match($0, /ret=(-?[0-9]+)/, m); r = m[1] + 0
                if (pending != "") {if (r < 0) neg++; else if (r < pending + 0) partial++}
                pending = ""}
            / vspace_ret: / {match($0, /ret=(-?[0-9]+)/, m); ns++; if (m[1] + 0 == 0) zero++}
            / vblocking: / {nb++}
            / vwait: / {nwait++}
            / xwrite_ret: / {nx++}
            / LOST / {lost++}
            END {printf "UPROBES vwrite=%d vwrite_partial=%d vwrite_neg=%d vspace=%d vspace_zero=%d vblocking=%d vwait=%d xwrite=%d lost_lines=%d\n",
                nw, partial, neg, ns, zero, nb, nwait, nx, lost}' "$2"
        ;;
    teardown)
        remove_probes
        echo "UPROBES removed: $(grep -c "^[pr]:$GRP/" "$T/uprobe_events" || true) perf2bmguid probes left, instance $([ -d "$I" ] && echo present || echo gone)"
        ;;
    *) die "usage: uprobes.sh check | setup PID | start | stop OUTFILE | teardown" ;;
esac
