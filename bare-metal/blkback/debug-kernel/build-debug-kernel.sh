#!/usr/bin/env bash
# Debug dom0 kernel (lockdep, DEBUG_ATOMIC_SLEEP, debug objects, KFENCE; KASAN
# optional) with the patched xen-blkback, from the exact Qubes config of a
# released kernel-devel.
# Usage: [KASAN=1] debug-kernel/build-debug-kernel.sh <uname -r> [check|bzimage|full] [LSMOD_FILE]
#   check    apply the Qubes spec patches and the series, merge the fragments,
#            compile xen-blkback (stock and patched) under the debug config.
#   bzimage  check + link the debug bzImage, then relink the patched module
#            against the debug vmlinux exports (no modules, nothing packed).
#   full     bzImage + all modules, packed as debug-kernel/kernel-<release>.tar.zst;
#            hours with the full Qubes module set, much less with LSMOD_FILE
#            (`lsmod` output from the target dom0, used for localmodconfig).
#   KASAN=1  also merge debug-kasan.config. Linux 6.18 has no Xen-PV-specific
#            KASAN setup, so a KASAN kernel is not expected to boot as PV dom0.
# Needs build/rebuild.sh <version> to have run first (sources and RPMs cached).
set -euo pipefail

KIT=$(cd "$(dirname "$0")/.." && pwd)
kver=${1:?uname -r of the base kernel, e.g. 6.18.64-1.qubes.fc41.x86_64}
mode=${2:-check}
lsmod_file=${3:-}
IMAGE=${IMAGE:-localhost/perf2bm-blkback-builder:f41}
W=$KIT/build/work/$kver
D=$KIT/debug-kernel/work/$kver
[ -f "$W/build.env" ] || { echo "run build/rebuild.sh for $kver first" >&2; exit 1; }
mkdir -p "$D"
[ -n "$lsmod_file" ] && cp "$lsmod_file" "$D/lsmod.txt"
name=perf2bm-blkback-dbgkernel-${kver//[^a-zA-Z0-9_.-]/_}
podman rm -f "$name" > /dev/null 2>&1 || true
exec podman run --rm --name "$name" --cpus 6 --memory 8g --memory-swap 8g --pids-limit 8192 \
	--network none -v "$KIT:/kit" -e "MODE=$mode" -e "KVER=$kver" -e "KASAN=${KASAN:-0}" "$IMAGE" bash -c '
set -euo pipefail
. /kit/build/work/$KVER/build.env
W=/kit/build/work/$KVER
D=/kit/debug-kernel/work/$KVER
S=$D/linux-$upstream
rel=${vr#*-}
suffix=bbdbg
[ "$KASAN" = 1 ] && suffix=bbdbgkasan
log() { printf "[dbgkernel %s] %s\n" "$(date -u +%T)" "$*"; }
if [ ! -f "$S/.bbkit-patched" ]; then
	rm -rf "$S" "$D/stock-blkback"
	log "extracting linux-$upstream"
	tar -xJf /kit/build/cache/tarballs/linux-$upstream.tar.xz -C "$D"
	log "applying $(wc -l < $W/qubes-spec-patches.txt) Qubes spec patches (kernel.spec.in PatchN order, fuzz 0)"
	while read -r p; do patch -p1 -F0 -s -d "$S" < "$W/qlk/$p"; done < "$W/qubes-spec-patches.txt"
	mkdir -p "$D/stock-blkback"
	cp -a "$S/drivers/block/xen-blkback/." "$D/stock-blkback/"
	for p in /kit/patches/000*.patch; do patch -p1 -F0 -s -d "$S" < "$p"; done
	touch "$S/.bbkit-patched"
fi
rpm2cpio "$(readlink -f "$W/rpms/$flavor-devel-$vr.x86_64.rpm")" | cpio -i --quiet --to-stdout "./usr/src/kernels/$KVER/.config" > "$S/.config"
log "base config: $(grep -c "=" "$S/.config") options from $flavor-devel-$vr"
cd "$S"
make -s olddefconfig
if [ -s "$D/lsmod.txt" ]; then
	log "localmodconfig from $D/lsmod.txt ($(($(wc -l < "$D/lsmod.txt") - 1)) modules)"
	yes "" | make -s LSMOD="$D/lsmod.txt" localmodconfig > /dev/null
fi
frags=/kit/debug-kernel/debug.config
[ "$KASAN" = 1 ] && frags="$frags /kit/debug-kernel/debug-kasan.config"
scripts/kconfig/merge_config.sh -m .config $frags > "$D/merge-$suffix.log" 2>&1
scripts/config --file .config --set-str LOCALVERSION "-$rel.$suffix.x86_64"
make -s olddefconfig
missing=0
: > "$D/config-check-$suffix.txt"
for f in $frags; do
	while IFS= read -r line; do
		case $line in
		"# CONFIG_"*" is not set") k=${line#\# }; k=${k%% *}; grep -q "^$k=" .config && { echo "NOT OFF $k" >> "$D/config-check-$suffix.txt"; missing=$((missing + 1)); } ;;
		CONFIG_*) grep -qx "$line" .config || { echo "NOT SET $line (got: $(grep -E "^${line%%=*}=|^# ${line%%=*} is not set" .config || echo absent))" >> "$D/config-check-$suffix.txt"; missing=$((missing + 1)); } ;;
		esac
	done < "$f"
done
cp .config "$D/config-$KVER-$suffix"
make -s -j6 modules_prepare
log "kernel release: $(make -s kernelrelease); fragment options not applied: $missing (config-check-$suffix.txt)"
for v in stock patched; do
	rm -rf "$D/check-$v-$suffix"; mkdir -p "$D/check-$v-$suffix"
	if [ $v = stock ]; then cp -a "$D/stock-blkback/." "$D/check-$v-$suffix/"; else cp -a drivers/block/xen-blkback/. "$D/check-$v-$suffix/"; fi
	make -j6 M="$D/check-$v-$suffix" W=1 KCFLAGS=-Werror KBUILD_MODPOST_WARN=1 modules > "$D/check-$v-$suffix.log" 2>&1 || { tail -30 "$D/check-$v-$suffix.log"; exit 1; }
	log "debug-config compile of $v xen-blkback: OK, $(grep -c " warning: " "$D/check-$v-$suffix.log" || true) compiler warnings, KASAN refs $(nm "$D/check-$v-$suffix/xen-blkback.ko" | grep -c __asan_ || true), might_sleep refs $(nm "$D/check-$v-$suffix/xen-blkback.ko" | grep -c -w __might_sleep || true), debug spinlock init refs $(nm "$D/check-$v-$suffix/xen-blkback.ko" | grep -c -w __raw_spin_lock_init || true)"
done
[ "$MODE" = check ] && { log "check mode done"; exit 0; }
start=$(date +%s)
target="bzImage"
[ "$MODE" = full ] && target="bzImage modules"
log "building $target, -j6"
make -j6 $target > "$D/$MODE-build-$suffix.log" 2>&1 || { tail -40 "$D/$MODE-build-$suffix.log"; exit 1; }
log "$target done in $(( ($(date +%s) - start) / 60 )) min; bzImage $(stat -c %s arch/x86/boot/bzImage) bytes"
[ -s Module.symvers ] || cp vmlinux.symvers Module.symvers
make -j6 M="$D/check-patched-$suffix" W=1 KCFLAGS=-Werror modules > "$D/relink-patched-$suffix.log" 2>&1 || { tail -20 "$D/relink-patched-$suffix.log"; exit 1; }
log "patched xen-blkback relinked against the debug vmlinux exports: OK (vermagic $(modinfo -F vermagic "$D/check-patched-$suffix/xen-blkback.ko"))"
[ "$MODE" = full ] || exit 0
release=$(make -s kernelrelease)
O=$D/out; rm -rf "$O"; mkdir -p "$O/boot"
make -s INSTALL_MOD_PATH="$O" INSTALL_MOD_STRIP=1 modules_install
cp arch/x86/boot/bzImage "$O/boot/vmlinuz-$release"
cp System.map "$O/boot/System.map-$release"
cp .config "$O/boot/config-$release"
tar -C "$O" -cf - boot lib | zstd -q -T6 -f -o "/kit/debug-kernel/kernel-$release.tar.zst"
(cd /kit/debug-kernel && sha256sum "kernel-$release.tar.zst" > "kernel-$release.tar.zst.sha256")
log "packed debug-kernel/kernel-$release.tar.zst"
'
