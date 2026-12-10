#!/bin/bash
# Runs as root in a qube: qvm-run -p -u root <vm> 'bash -s <MiB-per-CPU>' < io-check.sh
# One writer per vCPU (taskset) so every blk-mq queue, i.e. every blkback ring, carries I/O.
set -euo pipefail
MIB=${1:-64}
D=${BBKIT_IO_DIR:-/rw/bbkit-io}
ncpu=$(nproc)
ok=0
bad=0
drop() {
	sync
	echo 3 > /proc/sys/vm/drop_caches 2> /dev/null || true
}
verdict() {
	if [ "$1" = "$2" ]; then ok=$((ok + 1)); else bad=$((bad + 1)); echo "MISMATCH $3"; fi
}
rm -rf "$D"
mkdir -p "$D"
for c in $(seq 0 $((ncpu - 1))); do
	head -c $((MIB * 1048576)) /dev/urandom > "$D/pat.$c"
	sha256sum < "$D/pat.$c" | cut -d' ' -f1 > "$D/pat.$c.sha"
done
for c in $(seq 0 $((ncpu - 1))); do
	taskset -c "$c" dd if="$D/pat.$c" of="$D/direct.$c" bs=1M oflag=direct conv=fsync status=none &
done
wait
drop
for c in $(seq 0 $((ncpu - 1))); do
	verdict "$(taskset -c "$c" dd if="$D/direct.$c" bs=1M iflag=direct status=none | sha256sum | cut -d' ' -f1)" "$(cat "$D/pat.$c.sha")" "O_DIRECT cpu$c"
done
for c in $(seq 0 $((ncpu - 1))); do
	taskset -c "$c" cp "$D/pat.$c" "$D/buf.$c" &
done
wait
drop
for c in $(seq 0 $((ncpu - 1))); do
	verdict "$(taskset -c "$c" sha256sum < "$D/buf.$c" | cut -d' ' -f1)" "$(cat "$D/pat.$c.sha")" "buffered cpu$c"
done
find /usr/lib64 /usr/lib -xdev -type f -size +100k 2> /dev/null | awk 'NR <= 300' > "$D/files"
xargs -r -d '\n' sha256sum < "$D/files" > "$D/sums" 2> /dev/null || true
drop
if sha256sum --quiet -c "$D/sums" > /dev/null 2>&1; then ok=$((ok + 1)); else bad=$((bad + 1)); echo "MISMATCH root-disk reread"; fi
echo "IO-RESULT ok=$ok bad=$bad cpus=$ncpu mib_per_cpu=$MIB root_files=$(wc -l < "$D/files")"
rm -rf "$D"
