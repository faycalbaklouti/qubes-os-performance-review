#!/bin/bash
# dom0 live check for the qubes-desktop-linux-common "appmenus" PR.
# Counts the app-menu calls ("Updating/Removing appmenus for '<qube>'" lines
# of qubesd) for one auto-cleanup disposable (created, started, stopped) and
# for one named disposable (created, removed), first with the installed
# extension, then with the patched file, then restores the installed file.
# Usage, in dom0 as the default user (needs sudo):
#   bash live-check.sh /path/to/patched/__init__.py [disposable-template]
set -u
PATCHED=$1
DVM=${2:-$(qubes-prefs default_dispvm)}
EXT=$(python3 -c 'import qubesappmenusext; print(qubesappmenusext.__file__)')
BACKUP=/root/qubesappmenusext-__init__.py.stock

wait_qubesd() {
    for _ in $(seq 1 120); do
        qvm-ls dom0 >/dev/null 2>&1 && return 0
        sleep 1
    done
    echo "qubesd did not come back within 120 s"
    return 1
}

run_phase() {
    local phase=$1 t0 name ctl
    t0=$(date +%s)
    name=$(python3 -c 'import sys, qubesadmin
print(qubesadmin.Qubes().qubesd_call(sys.argv[1],
      "admin.vm.CreateDisposable").decode())' "$DVM")
    echo "$phase: disposable $name auto_cleanup=$(qvm-prefs "$name" auto_cleanup)"
    timeout 900 qvm-start "$name"; echo "$phase: qvm-start exit $?"
    timeout 600 qvm-shutdown --wait --timeout 300 "$name"
    echo "$phase: qvm-shutdown exit $?"
    # qubesd removes an auto-cleanup disposable after it stopped
    for _ in $(seq 1 300); do
        qvm-check --quiet "$name" 2>/dev/null || break
        sleep 1
    done
    if qvm-check --quiet "$name" 2>/dev/null; then
        echo "$phase: $name not removed after 300 s, killing it"
        qvm-kill "$name"
        qvm-remove -f "$name"
    fi
    ctl=perf2b2-am-ctl-$phase
    qvm-create --class DispVM --template "$DVM" --label red "$ctl"
    echo "$phase: qvm-create $ctl exit $?"
    qvm-remove -f "$ctl"; echo "$phase: qvm-remove $ctl exit $?"
    sudo journalctl --sync
    sudo journalctl -u qubesd --since "@$t0" -o short-iso | \
        grep -E "appmenus for '($name|$ctl)'"
    echo "RESULT $phase disposable=$name calls=$(sudo journalctl -u qubesd \
        --since "@$t0" -o cat | grep -cE "(Updating|Removing) appmenus for '$name'")" \
        "control=$ctl calls=$(sudo journalctl -u qubesd --since "@$t0" -o cat | \
        grep -cE "(Updating|Removing) appmenus for '$ctl'")"
}

echo "### versions"
rpm -q qubes-desktop-linux-common qubes-core-dom0 qubes-core-admin-client
echo "### extension $EXT"
sha256sum "$EXT" "$PATCHED"
stock_sha=$(sha256sum < "$EXT" | cut -d' ' -f1)
echo "### disposable template $DVM"
qvm-prefs "$DVM" template_for_dispvms
qvm-prefs "$DVM" guivm
qvm-features "$DVM" | grep -E '^(menu-items|default-menu-items|preload-dispvm-max|internal) '
preload=$(qvm-features "$DVM" preload-dispvm-max 2>/dev/null)
if [ -n "$preload" ] && [ "$preload" != 0 ]; then
    echo "PRECONDITION FAILED: $DVM has preload-dispvm-max=$preload"
    exit 2
fi
sudo cp -p "$EXT" "$BACKUP"

echo "### phase stock"
run_phase stock
echo "### phase patched"
sudo install -m 0644 "$PATCHED" "$EXT"
sudo systemctl restart qubesd
wait_qubesd
t_patched=$(date +%s)
run_phase patched
echo "### qubesd tracebacks while the patched file was installed:" \
    "$(sudo journalctl -u qubesd --since "@$t_patched" -o cat | grep -c Traceback)"
echo "### restore"
sudo cp -p "$BACKUP" "$EXT"
sudo systemctl restart qubesd
wait_qubesd
restored_sha=$(sha256sum < "$EXT" | cut -d' ' -f1)
echo "restored sha256 $restored_sha (stock $stock_sha)"
[ "$restored_sha" = "$stock_sha" ] && echo "RESTORED: yes" || echo "RESTORED: NO"
