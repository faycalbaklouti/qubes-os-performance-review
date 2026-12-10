#!/bin/bash
# perf2fork preflight, run in dom0 by kit/00-preflight.sh. Read-only except for
# files under $P2F_ROOT. Exits 1 if the host is not ready for the measurement.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
. "$here/p2f-common.sh"

fail=0
hard() { echo "FAIL: $*"; fail=1; }

echo "== perf2fork preflight $(date -u +%FT%TZ) on $(uname -n)"
echo "== release"
cat /etc/qubes-release 2>/dev/null || hard "/etc/qubes-release missing: not a Qubes dom0?"
echo "== dom0 packages"
rpm -q qubes-core-dom0 qubes-core-admin-client python3-qubesadmin qubes-core-qrexec-dom0 \
    qubes-gui-daemon qubes-desktop-linux-manager qubes-core-dom0-linux xen-hypervisor kernel 2>&1 || true
echo "== xen"
xl info | grep -E '^(xen_version|xen_commandline|nr_cpus|cores_per_socket|threads_per_core|cpu_mhz|total_memory|free_memory)' || true
echo "== cpufreq (cpu 0)"
xenpm get-cpufreq-para 0 2>/dev/null | grep -E 'scaling_driver|current_governor|turbo' || echo "(xenpm gave no data)"
echo "== enabled dom0 repositories"
dnf -q repolist --enabled 2>/dev/null || grep -H -E '^\[|^enabled' /etc/yum.repos.d/qubes-dom0.repo 2>/dev/null || true
echo "== source template $SRC_TEMPLATE"
if ! qvm-check --quiet "$SRC_TEMPLATE" 2>/dev/null; then
    hard "source template $SRC_TEMPLATE not found"
else
    klass=$(qvm-prefs "$SRC_TEMPLATE" klass)
    [[ $klass == TemplateVM ]] || hard "$SRC_TEMPLATE is a $klass, not a TemplateVM"
    if p2f_running "$SRC_TEMPLATE"; then
        hard "$SRC_TEMPLATE is running; shut it down (qvm-clone needs a consistent root volume)"
    fi
    if [[ ! -f $P2F_ROOT/src-template-prefs.before ]]; then
        qvm-prefs "$SRC_TEMPLATE" > "$P2F_ROOT/src-template-prefs.before"
        qvm-features "$SRC_TEMPLATE" > "$P2F_ROOT/src-template-features.before"
        qvm-volume info "$SRC_TEMPLATE:root" > "$P2F_ROOT/src-template-root.before" 2>&1 || true
    fi
    grep -E '^(os-version|template-buildtime|template-name|template-release|template-epoch|template-version)\b' \
        "$P2F_ROOT/src-template-features.before" || true
fi
echo "== existing $PREFIX-* qubes"
existing=$(qvm-ls --raw-list | grep -E "^$PREFIX-" || true)
if [[ -n $existing ]]; then
    hard "qubes with prefix $PREFIX- already exist (run 90-restore.sh first): $(echo "$existing" | tr '\n' ' ')"
else
    echo "(none)"
fi
echo "== preload settings"
qvm-features dom0 | grep -E '^preload-dispvm' || echo "(no preload-dispvm* feature on dom0)"
echo "default_dispvm=$(qubes-prefs default_dispvm 2>/dev/null || true)"
echo "== dom0 desktop session and X access"
if p2f_x_detect; then
    echo "X ok: DISPLAY=$DISPLAY XAUTHORITY=$XAUTHORITY GUI_USER=${GUI_USER:-?}"
else
    hard "cannot open the dom0 X display: log in to the dom0 desktop on the physical screen first"
fi
pgrep -f qvm-start-daemon >/dev/null || hard "qvm-start-daemon is not running: log in to the dom0 desktop first"
echo "== python qubesadmin"
python3 -c 'import qubesadmin, qubesadmin.events; print(qubesadmin.__file__)' || hard "python3 qubesadmin not importable"
echo "== memory"
xl info | awk '/^(total_memory|free_memory)/'
echo "== running qubes"
qvm-ls --running --raw-data --fields NAME,CLASS,MEMORY 2>/dev/null || qvm-ls --raw-data --fields NAME,STATE,CLASS
echo "== load"
cat /proc/loadavg
if ((fail)); then
    echo "PREFLIGHT: FAIL"
    exit 1
fi
echo "PREFLIGHT: OK"
