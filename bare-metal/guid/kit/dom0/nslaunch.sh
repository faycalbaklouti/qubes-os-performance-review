#!/bin/bash
# usage: nslaunch.sh BIN USER ENVPID PROGRAM [ARG...]
# Runs PROGRAM ARG... as USER with exactly the environment of process ENVPID, inside a private mount namespace in
# which BIN is bind-mounted over /usr/bin/qubes-guid. Nothing outside the namespace sees that bind mount, and the
# namespace ends with its last process. Needs root (unshare --mount, mount --bind, runuser).
set -euo pipefail
bin=$1
user=$2
envpid=$3
shift 3
[ -f "$bin" ] || { echo "nslaunch: no file $bin" >&2; exit 1; }
mapfile -d '' WENV < "/proc/$envpid/environ"
# shellcheck disable=SC2016
exec unshare --mount --propagation private -- /bin/bash -c '
    set -e
    bin=$1 user=$2 nargs=$3
    shift 3
    args=("${@:1:nargs}")
    envs=("${@:nargs+1}")
    mount --bind "$bin" /usr/bin/qubes-guid
    exec runuser -u "$user" -- /usr/bin/env -i "${envs[@]}" "${args[@]}"
' nslaunch "$bin" "$user" "$#" "$@" "${WENV[@]}"
