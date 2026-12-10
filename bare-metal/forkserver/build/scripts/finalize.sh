#!/bin/bash
set -euo pipefail
B=./build
PATCH_ADAPTED=${PATCH_ADAPTED:?}
cd "$B"
. ./build-info.env

latest() {
    local nevra
    nevra=$(awk -v r="qubes-vm-r4.3-$1" -v n="$2" '$1 == r && $2 == n && $3 ~ /\.x86_64$/ {print n "-" $3}' logs/repo-latest.txt)
    echo "${nevra:-none}"
}

{
    echo "CHECKED_AT=\"$(cat logs/checked-at.txt)\""
    echo "REPO_CURRENT_GUI_AGENT=\"$(latest current qubes-gui-agent)\""
    echo "REPO_CURRENT_TESTING_GUI_AGENT=\"$(latest current-testing qubes-gui-agent)\""
    echo "REPO_SECURITY_TESTING_GUI_AGENT=\"$(latest security-testing qubes-gui-agent)\""
    echo "REPO_CURRENT_CORE_AGENT=\"$(latest current qubes-core-agent)\""
    echo "REPO_CURRENT_TESTING_CORE_AGENT=\"$(latest current-testing qubes-core-agent)\""
    echo "REPO_CURRENT_CORE_QREXEC=\"$(latest current qubes-core-qrexec)\""
    echo "REPO_CURRENT_TESTING_CORE_QREXEC=\"$(latest current-testing qubes-core-qrexec)\""
    echo "BUILT_FOR_VERSION=\"$BUILT_FOR_VERSION\""
    echo "SOURCE_TAG=\"$SOURCE_TAG\""
    echo "SOURCE_COMMIT=\"$SOURCE_COMMIT\""
    echo "FILES_PKG=\"$FILES_PKG\""
    echo "STOCK_QUBES_SESSION_SHA256=\"$STOCK_QUBES_SESSION_SHA256\""
    echo "STOCK_DESKTOP_SHA256=\"$STOCK_DESKTOP_SHA256\""
    echo "PATCHED_QUBES_SESSION_SHA256=\"$PATCHED_QUBES_SESSION_SHA256\""
    echo "PATCHED_DESKTOP_SHA256=\"$PATCHED_DESKTOP_SHA256\""
    echo "PATCH_ADAPTED=\"$PATCH_ADAPTED\""
} >version.env

find . -type f ! -name SHA256SUMS ! -path './rebuild-check*' -printf '%P\n' | LC_ALL=C sort |
    xargs -d '\n' sha256sum >SHA256SUMS
cat version.env
wc -l SHA256SUMS
echo FINALIZE-OK
