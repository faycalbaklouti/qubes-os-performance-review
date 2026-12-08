#!/bin/bash
# Lab-only backup/restore timing on the throwaway qube pb-maint-1 (halted).
# Usage: bash lab_backup.sh prepare|run FILTER|clean
set -u
W=/var/tmp/pb-maint
QUBE=pb-maint-1

sampler() {  # $1 = log file; samples every 0.5 s until stop file exists
    local log=$1 qpid
    qpid=$(pgrep -o -x qubesd)
    : > "$log"
    while [ ! -e "$W/stop" ]; do
        t=$(date +%s.%N)
        ns=$(pgrep -c -x scrypt)
        rss=$(awk '/^VmRSS/{print $2}' /proc/$qpid/status)
        tmp=0
        for d in /tmp/tmp*; do
            [ -d "$d" ] || continue
            grep -qxF "$d" "$W/tmp-before" && continue
            k=$(du -sk "$d" 2>/dev/null | cut -f1); [ "${k:-0}" -gt "$tmp" ] && tmp=$k
        done
        cmp=$(ps -C gzip,zstd -o pcpu= | awk '{s+=$1} END {print s+0}')
        echo "$t scrypt=$ns qubesd_rss_kB=$rss tmpdir_kB=${tmp:-0} compr_pcpu=$cmp" >> "$log"
        sleep 0.5
    done
}

case "$1" in
prepare)
    mkdir -p "$W" && chmod 700 "$W"
    truncate -s 2G "$W/priv.img"
    dd if=/dev/urandom of="$W/priv.img" bs=1M count=300 conv=notrunc status=none
    (tar -cf - /usr/lib64 2>/dev/null | head -c 200M) | \
        dd of="$W/priv.img" bs=1M seek=1024 conv=notrunc status=none iflag=fullblock
    du -sh --apparent-size "$W/priv.img"; du -sh "$W/priv.img"
    /usr/bin/time -f "import: wall=%e s" qvm-volume import "$QUBE:private" "$W/priv.img"
    rm -f "$W/priv.img"
    echo 'pb-maint-test-passphrase' > "$W/pass"; chmod 600 "$W/pass"
    ;;
run)
    filt=$2
    rm -rf "$W/bk-$filt" "$W/stop"; mkdir -p "$W/bk-$filt"
    ls -d /tmp/tmp* > "$W/tmp-before" 2>/dev/null
    sampler "$W/sample-$filt.log" &
    sp=$!
    s=$(date +%s.%N)
    qvm-backup --yes --passphrase-file "$W/pass" --compress-filter "$filt" \
        "$W/bk-$filt" "$QUBE" > "$W/backup-$filt.out" 2>&1
    rc=$?
    e=$(date +%s.%N)
    touch "$W/stop"; wait $sp; rm -f "$W/stop"
    f=$(ls "$W/bk-$filt"/qubes-* | head -1)
    echo "backup filter=$filt rc=$rc wall=$(awk "BEGIN{print $e - $s}") s size=$(stat -c %s "$f")"
    tar -tvf "$f" | awk '{print $3, $6}' | tr '\n' ' '; echo
    awk '{for(i=2;i<=NF;i++){split($i,a,"="); if(a[2]+0>m[a[1]]) m[a[1]]=a[2]+0}} END {for(k in m) printf "max_%s=%s ", k, m[k]; print ""}' "$W/sample-$filt.log"
    awk 'NR==1{f=$2} {print $2}' "$W/sample-$filt.log" | sort | uniq -c | tr '\n' ' '; echo
    s=$(date +%s.%N)
    qvm-backup-restore --verify-only --passphrase-file "$W/pass" "$f" \
        > "$W/verify-$filt.out" 2>&1
    rc=$?
    e=$(date +%s.%N)
    echo "verify-only restore filter=$filt rc=$rc wall=$(awk "BEGIN{print $e - $s}") s"
    tail -n 3 "$W/verify-$filt.out"
    ;;
slow)
    # backup into a FIFO drained at ~15 MiB/s (stands in for a slow USB
    # stick / network target); watch the qubesd temp dir in /tmp (tmpfs)
    rm -f "$W/fifo" "$W/stop"; mkfifo "$W/fifo"
    python3 -c '
import sys, time
f = open(sys.argv[1], "rb", buffering=0); n = 0
while True:
    b = f.read(1 << 20)
    if not b: break
    n += len(b); time.sleep(1 / 15)
print("reader got", n, "bytes")' "$W/fifo" > "$W/reader.out" &
    rp=$!
    ls -d /tmp/tmp* > "$W/tmp-before" 2>/dev/null
    sampler "$W/sample-slow.log" &
    sp=$!
    s=$(date +%s.%N)
    qvm-backup --yes --passphrase-file "$W/pass" --compress-filter zstd \
        "$W/fifo" "$QUBE" > "$W/backup-slow.out" 2>&1
    rc=$?
    e=$(date +%s.%N)
    wait $rp
    touch "$W/stop"; wait $sp; rm -f "$W/stop"
    echo "slow-target backup rc=$rc wall=$(awk "BEGIN{print $e - $s}") s; $(cat "$W/reader.out")"
    awk '{for(i=2;i<=NF;i++){split($i,a,"="); if(a[2]+0>m[a[1]]) m[a[1]]=a[2]+0}} END {for(k in m) printf "max_%s=%s ", k, m[k]; print ""}' "$W/sample-slow.log"
    awk 'NR%6==1{print substr($1,7,6), $2, $3, $4}' "$W/sample-slow.log" | tr '\n' ';'; echo
    ;;
clean)
    rm -rf "$W"
    ;;
esac
