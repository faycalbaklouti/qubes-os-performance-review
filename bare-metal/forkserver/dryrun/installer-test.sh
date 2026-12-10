#!/bin/bash
# Runs guest/install-in-template.sh in the dry-run container against a fake
# template layout (stock files from build/overlay, stub services), for arm a
# and then arm b, and checks files, wrappers, trace lines and the collector.
set -euo pipefail
cd /kit
. build/version.env
QS=/usr/bin/qubes-session
DT=/etc/xdg/autostart/qubes-qrexec-fork-server.desktop
sha() { sha256sum "$1" | cut -d' ' -f1; }
fail() { echo "FAIL: $*"; exit 1; }

fake_template() {
    rm -f /etc/qubes-rpc/*.p2f-orig /usr/bin/qubes-session-autostart.p2f-orig
    mkdir -p /etc/xdg/autostart /etc/qubes-rpc /usr/share/applications /usr/lib/tmpfiles.d /run/perf2fork
    chmod 1777 /run/perf2fork
    install -m 0755 build/overlay/stock$QS $QS
    install -m 0644 build/overlay/stock$DT $DT
    printf '#!/bin/sh\necho wfs-orig-ran "$@"\n' > /etc/qubes-rpc/qubes.WaitForSession
    printf '#!/bin/sh\necho wfrs-orig-ran\nexit 3\n' > /etc/qubes-rpc/qubes.WaitForRunningSystem
    printf '#!/usr/bin/python3\nimport sys\nprint("autostart-orig-ran", *sys.argv[1:])\n' > /usr/bin/qubes-session-autostart
    chmod 0755 /etc/qubes-rpc/qubes.WaitForSession /etc/qubes-rpc/qubes.WaitForRunningSystem /usr/bin/qubes-session-autostart
    rm -rf /root/p2f /run/perf2fork/trace.log
    mkdir -p /root/p2f/overlay
    cp -r kit/guest /root/p2f/
    cp -r build/overlay* /root/p2f/overlay/
}

for arm in a b; do
    echo "== arm $arm"
    fake_template
    P2F_PROBE_EXEC=true bash /root/p2f/guest/install-in-template.sh "$arm"
    if [[ $arm == a ]]; then
        want_qs=$STOCK_QUBES_SESSION_SHA256 want_dt=$STOCK_DESKTOP_SHA256
    else
        want_qs=$PATCHED_QUBES_SESSION_SHA256 want_dt=$PATCHED_DESKTOP_SHA256
    fi
    [[ $(sha $QS) == "$want_qs" ]] || fail "arm $arm: $QS sha $(sha $QS), want $want_qs"
    [[ $(sha $DT) == "$want_dt" ]] || fail "arm $arm: $DT sha $(sha $DT), want $want_dt"
    [[ $(stat -c %a $QS) == 755 && $(stat -c %a $DT) == 644 ]] || fail "arm $arm: modes $(stat -c %a $QS) $(stat -c %a $DT)"
    out=$(/etc/qubes-rpc/qubes.WaitForSession x y)
    [[ $out == "wfs-orig-ran x y" ]] || fail "WaitForSession wrapper output: $out"
    rc=0
    /etc/qubes-rpc/qubes.WaitForRunningSystem > /dev/null || rc=$?
    [[ $rc == 3 ]] || fail "WaitForRunningSystem wrapper lost the exit code ($rc)"
    out=$(/usr/bin/qubes-session-autostart QUBES X-QUBES)
    [[ $out == "autostart-orig-ran QUBES X-QUBES" ]] || fail "autostart wrapper output: $out"
    /usr/lib/perf2fork/p2f-probe
    grep -q '^Exec=/usr/lib/perf2fork/p2f-probe$' /usr/share/applications/perf2fork-probe.desktop || fail "probe desktop entry"
    events=$(awk '{print $3}' /run/perf2fork/trace.log | tr '\n' ' ')
    [[ $events == "wfs-start wfs-end:0 wfrs-start wfrs-end:3 autostart-start autostart-end:0 probe-start " ]] ||
        fail "trace events: $events"
    grep -q "^arm=$arm$" /usr/lib/perf2fork/MANIFEST || fail "MANIFEST arm"
    python3 kit/dom0/p2f-guest-collect.py > /tmp/guest-$arm.json
    python3 - "$arm" "$want_qs" <<'EOF'
import json, sys
arm, want = sys.argv[1], sys.argv[2]
g = json.load(open('/tmp/guest-%s.json' % arm))
assert [e['event'] for e in g['trace']][-1] == 'probe-start', g['trace']
assert g['files']['/usr/bin/qubes-session'] == want, g['files']
assert g['manifest']['arm'] == arm, g['manifest']
assert 'error' in g['journal'] or 'gaps' in g['journal'], g['journal']
print('collector ok: %d trace events, journal: %s' % (len(g['trace']), g['journal'].get('error', 'present')))
EOF
    echo "arm $arm: ok"
done

echo "== mismatched template is refused"
fake_template
printf '\n# local edit\n' >> $QS
if P2F_PROBE_EXEC=true bash /root/p2f/guest/install-in-template.sh b > /tmp/refuse.log 2>&1; then
    fail "installer accepted a template whose qubes-session matches no overlay"
fi
grep -q 'match no overlay stock files' /tmp/refuse.log || fail "unexpected refusal message: $(cat /tmp/refuse.log)"
echo "refused as expected"
echo "installer-test: all ok"
