#!/bin/bash
# Pre-fix / post-fix check of autostart-dropins/print-applet.desktop
# (qubes-core-agent-linux). Not part of the upstream commit.
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/vm-idle
S=$I/scratch/print-applet
PY=$I/venv/bin/python3
rm -rf "$S"
mkdir -p "$S"

# The real autostart entry from Debian 13 (trixie), system-config-printer 1.5.18-4
deb=$S/system-config-printer_1.5.18-4_all.deb
curl -sfo "$deb" https://deb.debian.org/debian/pool/main/s/system-config-printer/system-config-printer_1.5.18-4_all.deb || exit 1
sha256sum "$deb"
dpkg-deb --fsys-tarfile "$deb" | tar -x -C "$S" ./etc/xdg/autostart/print-applet.desktop
entry=$S/etc/xdg/autostart/print-applet.desktop
echo "== $entry (from the Debian package)"
cat "$entry" | grep -v '^Name\[\|^Comment\['
echo "== desktop-file-validate on the Debian file"
desktop-file-validate "$entry"; echo "exit status: $?"

for v in upstream fixed; do
    case $v in
        upstream) tree=$I/scratch/cal-upstream ;;
        fixed) tree=$I/qubes-core-agent-linux ;;
    esac
    echo
    echo "===== $v: $(git -C "$tree" log --format='%h %s' -1)"
    root=$S/$v-root
    # the same command install-common runs for the Debian (install-deb) and RPM builds
    make -s -C "$tree/autostart-dropins" install DESTDIR="$root"
    dropin=$root/etc/qubes/autostart/print-applet.desktop.d/30_qubes.conf
    if [ -f "$dropin" ]; then
        echo "installed: ${dropin#$root}"
        cat "$dropin"
    else
        echo "FAIL: ${dropin#$root} not installed"
    fi
    if grep -qx 'AutostartCondition=if-exists /run/qubes-service/cups' "$dropin" 2>/dev/null; then
        echo "PASS: drop-in has the cups service condition"
    else
        echo "FAIL: drop-in with the cups service condition missing"
    fi
    # dh_install copies every path matching a line of debian/qubes-core-agent.install
    # (relative to the install root); the RPM spec lists a %files glob.
    "$PY" - "$tree" "$root" "${dropin#$root/}" <<'EOF'
import fnmatch, glob, os, sys
tree, root, rel = sys.argv[1:4]
pkg = None
with open(os.path.join(tree, "debian/qubes-core-agent.install")) as f:
    for line in f:
        pattern = line.split("#")[0].split()
        if not pattern:
            continue
        for match in glob.glob(os.path.join(root, pattern[0])):
            m = os.path.relpath(match, root)
            if rel == m or rel.startswith(m + "/"):
                pkg = pattern[0]
print(("PASS" if pkg else "FAIL") + ": Debian qubes-core-agent.install entry covering it: %s" % pkg)
with open(os.path.join(tree, "rpm_spec/core-agent.spec.in")) as f:
    rpm = [l.split()[-1] for l in f if l.startswith("%config /etc/qubes/autostart/")]
print(("PASS" if any(fnmatch.fnmatch("/" + rel, g) for g in rpm) else "FAIL")
      + ": RPM %%files globs: %s" % rpm)
EOF
    "$PY" "$I/scripts/print_applet_check.py" "$tree" "$root/etc/qubes/autostart" "$entry" "$S/$v-merged.desktop"
    echo "== desktop-file-validate on the entry as qubes-session-autostart sees it"
    desktop-file-validate "$S/$v-merged.desktop"; echo "exit status: $?"
done

echo
echo "===== desktop-file-validate and the absolute path in AutostartCondition"
# The existing upstream evolution-alarm-notify drop-in uses the same absolute form:
grep -H AutostartCondition "$I"/scratch/cal-upstream/autostart-dropins/*.desktop
# the same Debian entry with that existing drop-in merged in, for comparison
sed "s|^\[Desktop Entry\]$|[Desktop Entry]\nAutostartCondition=if-exists /run/qubes-service/evolution-data-server|" "$entry" > "$S/evolution-style.desktop"
desktop-file-validate "$S/evolution-style.desktop"; echo "exit status: $?"
# a path relative to XDG_CONFIG_HOME (the GNOME reading) is accepted
sed "s|^\[Desktop Entry\]$|[Desktop Entry]\nAutostartCondition=if-exists qubes-service/cups|" "$entry" > "$S/relative.desktop"
desktop-file-validate "$S/relative.desktop"; echo "exit status: $?"
