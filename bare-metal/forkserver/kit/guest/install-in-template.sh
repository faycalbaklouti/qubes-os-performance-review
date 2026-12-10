#!/bin/bash
# Runs as root INSIDE a throwaway clone of the template, never in the original.
# Installs arm "a" (stock files, checked) or arm "b" (patched files), plus the
# same trace wrappers and probe app in both arms.
#
# Usage: install-in-template.sh a|b      (P2F_NO_TRACE=1 skips the wrappers)
set -euo pipefail
trap 'echo "install-in-template: failed at line $LINENO: $BASH_COMMAND" >&2' ERR

arm=${1:?usage: install-in-template.sh a|b}
case $arm in a|b) ;; *) echo "arm must be a or b" >&2; exit 2 ;; esac
src=$(cd "$(dirname "$0")/.." && pwd)
QS=/usr/bin/qubes-session
DT=/etc/xdg/autostart/qubes-qrexec-fork-server.desktop
LIB=/usr/lib/perf2fork
PROBE_EXEC=${P2F_PROBE_EXEC:-xfce4-terminal --disable-server --title=perf2fork-probe}

sha() { sha256sum "$1" | cut -d' ' -f1; }

overlay=""
for d in "$src"/overlay/*/; do
    d=${d%/}
    if [[ -f $d/stock$QS && -f $d/stock$DT ]] &&
       [[ $(sha "$d/stock$QS") == "$(sha "$QS")" && $(sha "$d/stock$DT") == "$(sha "$DT")" ]]; then
        overlay=$d
        break
    fi
done
if [[ -z $overlay ]]; then
    echo "ERROR: $QS and $DT in this template match no overlay stock files." >&2
    echo "Installed package: $(rpm -qf "$QS" 2>&1)" >&2
    echo "Build an overlay for this version with build/rebuild.sh, then rerun setup." >&2
    exit 1
fi
echo "overlay: $(basename "$overlay")"

if [[ $arm == b ]]; then
    install -m 0755 -o root -g root "$overlay/patched$QS" "$QS"
    install -m 0644 -o root -g root "$overlay/patched$DT" "$DT"
fi
if command -v restorecon >/dev/null; then
    restorecon -F "$QS" "$DT" 2>/dev/null || true
fi

mkdir -p "$LIB"
first_word=${PROBE_EXEC%% *}
command -v "$first_word" >/dev/null || { echo "ERROR: probe program $first_word not installed" >&2; exit 1; }
cat > "$LIB/p2f-probe" <<EOF
#!/bin/bash
# perf2fork probe: log the moment the app command runs, then start a real GUI app.
read -r up _ < /proc/uptime
printf '%s %s %s %s\n' "\$EPOCHREALTIME" "\$up" probe-start "\$\$" 2>/dev/null >> /run/perf2fork/trace.log || :
exec $PROBE_EXEC
EOF
chmod 0755 "$LIB/p2f-probe"
cat > /usr/share/applications/perf2fork-probe.desktop <<EOF
[Desktop Entry]
Type=Application
Name=perf2fork probe
Exec=$LIB/p2f-probe
Terminal=false
NoDisplay=true
EOF
cat > /usr/lib/tmpfiles.d/perf2fork.conf <<'EOF'
d /run/perf2fork 1777 root root -
EOF

wrap() {
    local f=$1 ev=$2
    [[ -e $f ]] || { echo "ERROR: $f does not exist" >&2; exit 1; }
    [[ -e $f.p2f-orig ]] || mv "$f" "$f.p2f-orig"
    cat > "$f" <<EOF
#!/bin/bash
# perf2fork trace wrapper (throwaway template clone only). Original: $f.p2f-orig
p2f_t() { local up _; read -r up _ < /proc/uptime; printf '%s %s %s %s\n' "\$EPOCHREALTIME" "\$up" "\$1" "\$\$" 2>/dev/null >> /run/perf2fork/trace.log || :; }
p2f_t $ev-start
$f.p2f-orig "\$@"
rc=\$?
p2f_t $ev-end:\$rc
exit \$rc
EOF
    chmod 0755 "$f"
}

if [[ ${P2F_NO_TRACE:-0} != 1 ]]; then
    wrap /etc/qubes-rpc/qubes.WaitForSession wfs
    wrap /etc/qubes-rpc/qubes.WaitForRunningSystem wfrs
    wrap /usr/bin/qubes-session-autostart autostart
    if command -v restorecon >/dev/null; then
        restorecon -F /etc/qubes-rpc/qubes.WaitForSession /etc/qubes-rpc/qubes.WaitForRunningSystem \
            /usr/bin/qubes-session-autostart "$LIB/p2f-probe" 2>/dev/null || true
    fi
fi

# MANIFEST is read back by setup and by every guest collection.
{
    echo "arm=$arm"
    echo "overlay=$(basename "$overlay")"
    echo "installed_at=$(date -u +%FT%TZ)"
    echo "trace=$([[ ${P2F_NO_TRACE:-0} == 1 ]] && echo off || echo on)"
    echo "qubes_session_sha256=$(sha "$QS")"
    echo "forkserver_desktop_sha256=$(sha "$DT")"
    echo "probe_exec=$PROBE_EXEC"
    { rpm -q qubes-gui-agent qubes-core-agent qubes-core-qrexec 2>&1 || true; } | sed 's/^/rpm=/'
    echo "owner=$(rpm -qf "$QS" 2>&1)"
} > "$LIB/MANIFEST"
rpm -V "$(rpm -qf "$QS")" > "$LIB/rpm-verify.txt" 2>&1 || true
cat "$LIB/MANIFEST"
echo "install-in-template: arm $arm done"
