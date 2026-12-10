#!/usr/bin/env bash
# Builds localhost/perf2bm-blkback-builder:f41 from the Fedora 41 archive (F41 is EOL).
# Uses a named, capped `podman run` + `podman commit` instead of `podman build`,
# so every container of this kit is named perf2bm-blkback-* and has limits.
set -euo pipefail

IMAGE=${IMAGE:-localhost/perf2bm-blkback-builder:f41}
BASE=${BASE:-registry.fedoraproject.org/fedora:41}
NAME=perf2bm-blkback-mkimage
HERE=$(cd "$(dirname "$0")" && pwd)

PKGS=(
	gcc make binutils elfutils-libelf-devel kmod rpm cpio xz zstd gzip tar
	diffutils patch findutils perl-interpreter python3 bc flex bison dwarves
	openssl openssl-devel elfutils-devel gnupg2 git-core rsync hostname which
	file
)

podman rm -f "$NAME" >/dev/null 2>&1 || true
trap 'podman rm -f "$NAME" >/dev/null 2>&1 || true' EXIT

podman run --name "$NAME" --cpus 4 --memory 4g --memory-swap 4g \
	--pids-limit 4096 \
	-v "$HERE/fedora41-archive.repo:/etc/yum.repos.d/zz-fedora41-archive.repo:ro,Z" \
	"$BASE" bash -c '
		set -euo pipefail
		rm -f /etc/yum.repos.d/fedora*.repo
		dnf -y --setopt=install_weak_deps=False install '"${PKGS[*]}"'
		dnf clean all
		gcc --version | head -1 > /etc/perf2bm-gcc-version
		rpm -q gcc binutils kmod rpm > /etc/perf2bm-tool-versions
	'
podman commit "$NAME" "$IMAGE" >/dev/null
echo "image $IMAGE: $(podman run --rm --name perf2bm-blkback-probe --cpus 1 --memory 512m --network none "$IMAGE" cat /etc/perf2bm-gcc-version)"
