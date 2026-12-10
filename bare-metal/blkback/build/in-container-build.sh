#!/usr/bin/env bash
# Runs inside localhost/perf2bm-blkback-builder:f41 with the kit mounted at /kit.
# Usage: in-container-build.sh <uname -r>   (sources from fetch-sources.sh)
set -euo pipefail

kver=${1:?uname -r}
W=/kit/build/work/$kver
OUT=/kit/modules/$kver
# shellcheck source=/dev/null
. "$W/build.env"
: "${flavor:?}" "${vr:?}" "${tag:?}" "${upstream:?}"
log() { printf '[build %s] %s\n' "$kver" "$*"; }

rpm --import /kit/build/keys/qubes-release-4.3-signing-key.asc
: > "$W/rpm-K.txt"
for r in "$W"/rpms/*.rpm; do
	rpm -K --define '_pkgverify_level all' "$(readlink -f "$r")" | tee -a "$W/rpm-K.txt"
done
nrpm=$(find "$W/rpms" -name '*.rpm' | wc -l)
[ "$nrpm" = 2 ] && [ "$(grep -c 'digests signatures OK' "$W/rpm-K.txt")" = "$nrpm" ] ||
	{ log "RPM signature check failed ($nrpm RPMs)"; exit 1; }

rm -rf "$W/kdev" "$W/kpkg"
mkdir -p "$W/kdev" "$W/kpkg"
(cd "$W/kdev" && rpm2cpio "$(readlink -f "$W/rpms/$flavor-devel-$vr.x86_64.rpm")" | cpio -idm --quiet)
(cd "$W/kpkg" && rpm2cpio "$(readlink -f "$W/rpms/$flavor-modules-$vr.x86_64.rpm")" | cpio -idm --quiet '*xen-blkback*' '*modules.builtin')
KDIR=$W/kdev/usr/src/kernels/$kver
[ -f "$KDIR/Module.symvers" ] || { log "no kernel-devel tree at $KDIR"; exit 1; }
distro_ko_xz=$(find "$W/kpkg" -name 'xen-blkback.ko*' | head -1)
[ -n "$distro_ko_xz" ] || { log "distro package has no xen-blkback module (built in?)"; grep -i blkback "$W"/kpkg/*/modules/*/modules.builtin "$W"/kpkg/lib/modules/*/modules.builtin 2>/dev/null; exit 1; }
mkdir -p "$OUT/distro" "$OUT/stock" "$OUT/p1" "$OUT/patched"
case $distro_ko_xz in
*.xz) xz -dc "$distro_ko_xz" > "$OUT/distro/xen-blkback.ko" ;;
*.zst) zstd -qdc "$distro_ko_xz" > "$OUT/distro/xen-blkback.ko" ;;
*) cp "$distro_ko_xz" "$OUT/distro/xen-blkback.ko" ;;
esac
echo "${distro_ko_xz#"$W/kpkg"}" > "$OUT/distro/PATH-IN-RPM"

plugin_flags=
plugin_note="none (kernel built without GCC plugins)"
if grep -qw latent_entropy "$KDIR/Module.symvers" && [ -f "$KDIR/scripts/gcc-plugins/latent_entropy_plugin.so" ]; then
	if grep -q '^CONFIG_GCC_PLUGIN_LATENT_ENTROPY=y' "$KDIR/include/config/auto.conf"; then
		plugin_note="latent_entropy (from kernel-devel config)"
	else
		plugin_flags="-fplugin=$KDIR/scripts/gcc-plugins/latent_entropy_plugin.so -DLATENT_ENTROPY_PLUGIN -DGCC_PLUGINS"
		plugin_note="latent_entropy added explicitly: vmlinux exports latent_entropy, but the packaged kernel-devel .config says '# CONFIG_GCC_PLUGINS is not set'"
	fi
fi
log "gcc plugins: $plugin_note"

cc_kernel=$(sed -n 's/^CONFIG_CC_VERSION_TEXT="\(.*\)"$/\1/p' "$KDIR/.config")
cc_here=$(gcc --version | head -1)
log "kernel built with: $cc_kernel"
log "container gcc:     $cc_here"

for v in stock p1 patched; do
	rm -rf "$W/obj-$v"
	cp -a "$W/src-$v" "$W/obj-$v"
	printf '#include <linux/module.h>\nMODULE_VERSION("bbkit-%s");\n' "$v" > "$W/obj-$v/bbkit_id.c"
	echo 'xen-blkback-y += bbkit_id.o' >> "$W/obj-$v/Makefile"
	log "building $v (W=1 KCFLAGS=-Werror, runtime id bbkit-$v)"
	make -C "$KDIR" M="$W/obj-$v" W=1 KCFLAGS="-Werror $plugin_flags" -j4 modules > "$W/build-$v.log" 2>&1 ||
		{ cat "$W/build-$v.log"; exit 1; }
	warnings=$(grep -c -i 'warning:' "$W/build-$v.log" || true)
	install -m 0644 "$W/obj-$v/xen-blkback.ko" "$OUT/$v/xen-blkback.ko"
	cp "$W/build-$v.log" "$OUT/$v/build.log"
	log "$v built, $warnings warnings"
done

modver_check() {
	local ko=$1 bad=0 n=0 crc sym want
	while read -r crc sym; do
		n=$((n + 1))
		want=$(awk -v s="$sym" '$2 == s { print $1; exit }' "$KDIR/Module.symvers")
		if [ -z "$want" ] && [ "$sym" != module_layout ]; then
			echo "  missing in Module.symvers: $sym"
			bad=$((bad + 1))
		elif [ -n "$want" ] && [ "$((crc))" != "$((want))" ]; then
			echo "  CRC mismatch: $sym $crc != $want"
			bad=$((bad + 1))
		fi
	done < <(modprobe --dump-modversions "$ko")
	echo "  $n symbol versions checked, $bad mismatches"
	return "$bad"
}

init_fns() { objdump -t "$1" | awk '/ \.init\.text\t/ { print $NF }' | sort -u; }
fn_sizes() { nm -S --defined-only "$1" | awk '$3 ~ /^[tT]$/ { print $4, $2 }' | grep -v -w -F -f <(init_fns "$1"; echo init_module) | sort; }
code_vs_distro() {
	local same total
	fn_sizes "$OUT/distro/xen-blkback.ko" > "$W/fn-distro"
	fn_sizes "$1" > "$W/fn-this"
	same=$(comm -12 "$W/fn-distro" "$W/fn-this" | wc -l)
	total=$(wc -l < "$W/fn-distro")
	echo "$same/$total non-init functions with identical size; differing: $(comm -3 "$W/fn-distro" "$W/fn-this" | awk '{ print $1 }' | sort -u | tr '\n' ' ')(init functions excluded, latent_entropy randomizes them per build: $(init_fns "$1" | tr '\n' ' '))"
}

{
	echo "# xen-blkback modules for $kver ($flavor $vr)"
	echo "qubes-linux-kernel tag: $tag ($(cat "$W/qlk.commit"))"
	echo "upstream source: linux-$upstream.tar.xz, $(grep -m1 -o 'Good signature from "[^"]*"' "/kit/build/cache/tarballs/linux-$upstream.tar.xz.verified")"
	echo "qubes patches touching xen-blkback: $(wc -l < "$W/qubes-patches-touching-blkback.txt")"
	echo "RPM signatures: $(grep -c 'digests signatures OK' "$W/rpm-K.txt")/2 OK with qubes-release-4.3-signing-key"
	echo "kernel compiler: $cc_kernel"
	echo "build compiler:  $cc_here"
	echo "compiler match:  $([ "$cc_kernel" = "$cc_here" ] && echo yes || echo NO)"
	echo "gcc plugins: $plugin_note"
	echo "build flags: make M=... W=1 KCFLAGS=\"-Werror${plugin_flags:+ <latent_entropy plugin>}\" modules, plus bbkit_id.c (MODULE_VERSION only, no code)"
	echo "module loader checks: vermagic; CONFIG_MODVERSIONS=$(grep -q '^CONFIG_MODVERSIONS=y' "$KDIR/.config" && echo y || echo 'n (no symbol CRCs to check)')"
	echo
	dv=$(modinfo -F vermagic "$OUT/distro/xen-blkback.ko")
	echo "distro module: ${distro_ko_xz#"$W/kpkg"}"
	echo "  vermagic:   $dv"
	echo "  signer:     $(modinfo -F signer "$OUT/distro/xen-blkback.ko" || true) ($(modinfo -F sig_hashalgo "$OUT/distro/xen-blkback.ko" || true))"
	for v in stock p1 patched; do
		ko=$OUT/$v/xen-blkback.ko
		vm=$(modinfo -F vermagic "$ko")
		echo "$v module: modules/$kver/$v/xen-blkback.ko"
		echo "  sha256:     $(sha256sum "$ko" | cut -d' ' -f1)"
		echo "  vermagic:   $vm ($([ "$vm" = "$dv" ] && echo "matches distro" || echo "DIFFERS from distro"))"
		echo "  runtime id: /sys/module/xen_blkback/version = $(modinfo -F version "$ko"), srcversion $(modinfo -F srcversion "$ko")"
		echo "  signed:     $(modinfo -F signer "$ko" | grep -q . && echo yes || echo "no (unsigned)")"
		echo "  code vs distro: $(code_vs_distro "$ko")"
		echo "  build warnings: $(grep -c -i 'warning:' "$W/build-$v.log" || true)"
		if grep -q '^CONFIG_MODVERSIONS=y' "$KDIR/.config"; then
			echo "  modversions vs kernel-devel Module.symvers:"
			modver_check "$ko"
		fi
		echo "  parameters: $(modinfo -F parm "$ko" | cut -d: -f1 | sort | tr '\n' ' ')"
	done
} | tee "$OUT/BUILD-INFO.txt"

{
	echo "# Module-loading policy in the $kver config (kernel-devel .config)"
	grep -E '^(# )?CONFIG_(MODULE_SIG[A-Z_]*|MODULE_COMPRESS[A-Z_]*|SECURITY_LOCKDOWN_LSM[A-Z_]*|LOCK_DOWN_[A-Z_]*|LSM|IMA_APPRAISE[A-Z_]*|IMA_ARCH_POLICY|SYSTEM_TRUSTED_KEYRING|SECONDARY_TRUSTED_KEYRING|INTEGRITY_PLATFORM_KEYRING|LOAD_UEFI_KEYS|MODVERSIONS|XEN_BLKDEV_BACKEND|PM_DEBUG|PM_SLEEP_DEBUG|SUSPEND|HIBERNATION|FREEZER|HIST_TRIGGERS|FUNCTION_TRACER|DYNAMIC_FTRACE|SCHEDSTATS|SCHED_INFO|KFENCE|KASAN|PROVE_LOCKING|DEBUG_ATOMIC_SLEEP|HZ|NO_HZ_IDLE|NO_HZ_FULL|PREEMPT[A-Z_]*|RUST)[= ]' "$KDIR/.config" | sort
} > "$OUT/kernel-config-policy.txt"
(cd "$OUT" && sha256sum distro/xen-blkback.ko stock/xen-blkback.ko p1/xen-blkback.ko patched/xen-blkback.ko > SHA256SUMS)
rm -rf "$W/kdev" "$W/kpkg" "$W/obj-stock" "$W/obj-p1" "$W/obj-patched" "$W/fn-distro" "$W/fn-this"
log "done: $OUT"
