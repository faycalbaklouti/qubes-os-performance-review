#!/bin/bash
set -euo pipefail
B=./build
NAME=perf2bm-fork-build
IMAGE=registry.fedoraproject.org/fedora:44
trap 'echo "JOB-FAILED rc=$?"' ERR
mkdir -p "$B/logs"
if ! podman container exists "$NAME"; then
    podman run -d --name "$NAME" --memory 3g --cpus 4 -v "$B:/out" "$IMAGE" sleep infinity
fi
podman inspect --format 'container {{.Name}} memory={{.HostConfig.Memory}} nanocpus={{.HostConfig.NanoCpus}}' "$NAME"
podman image inspect --format '{{.Id}} {{.Digest}} {{.Created}}' "$IMAGE" >"$B/logs/image.txt"
podman exec -e OUT=/out "$NAME" bash /out/scripts/inner.sh setup
podman exec -e OUT=/out "$NAME" bash /out/scripts/inner.sh versions
echo JOB-DONE
