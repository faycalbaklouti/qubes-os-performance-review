#!/bin/bash
# usage: install-bins.sh install|remove|status
# install: mounts a 64 MiB tmpfs at /run/perf2bm-guid (suid allowed; /tmp and /run are nosuid) and installs the
#          kit's qubes-guid arms there as root:qubes 4750, the mode of /usr/bin/qubes-guid. /usr/bin is not touched
#          and nothing survives a reboot.
# remove:  unmounts it; refuses while a kit qubes-guid still runs.
set -euo pipefail
# shellcheck source=lib.sh
. "$(dirname "$0")/lib.sh"
case ${1:-status} in
    install)
        [ -s "$D0/bins/SHA256SUMS" ] || die "no kit binaries in $D0/bins (run guid-ab.sh push first)"
        (cd "$D0/bins" && sha256sum -c --quiet SHA256SUMS) || die "the binaries in $D0/bins do not match their SHA256SUMS"
        id -nG "$XUSER" | tr ' ' '\n' | grep -qx qubes || die "$XUSER is not in group qubes: a 4750 root:qubes binary would not run"
        if ! mountpoint -q "$BINDIR"; then
            mkdir -p "$BINDIR"
            mount -t tmpfs -o mode=0755,size=64m,suid,nodev perf2bm-guid "$BINDIR"
        fi
        case ",$(findmnt -n -o OPTIONS "$BINDIR")," in *,nosuid,*) die "$BINDIR is mounted nosuid" ;; esac
        for arm in stock patched distro; do
            install -o root -g qubes -m 4750 "$D0/bins/qubes-guid.$arm" "$BINDIR/qubes-guid.$arm"
        done
        cp "$D0/bins/SHA256SUMS" "$D0/bins/BUILD-INFO.txt" "$BINDIR/"
        (cd "$BINDIR" && sha256sum -c SHA256SUMS) | sed 's/^/INSTALLED /'
        for arm in stock patched; do
            echo "MARKER $arm: $(grep -a -o 'PERF2GUID-ARM=[a-z]*' "$BINDIR/qubes-guid.$arm" | tr '\n' ' ')"
        done
        echo "DISTRO copy is /usr/bin/qubes-guid byte for byte: $(cmp -s "$BINDIR/qubes-guid.distro" /usr/bin/qubes-guid && echo yes || echo NO)"
        echo "MOUNT $(findmnt -n -o SOURCE,FSTYPE,OPTIONS "$BINDIR")"
        find "$BINDIR" -maxdepth 1 -type f -printf 'LS %M %u:%g %s %f\n' | sort -k5
        ;;
    remove)
        pids=$(kit_guid_pids | tr '\n' ' ')
        [ -z "$pids" ] || die "kit qubes-guid processes still run: $pids (restore.sh stops them)"
        if mountpoint -q "$BINDIR"; then umount "$BINDIR"; fi
        rmdir "$BINDIR" 2> /dev/null || true
        echo "REMOVED $BINDIR: mounted=$(mountpoint -q "$BINDIR" 2> /dev/null && echo yes || echo no) exists=$([ -e "$BINDIR" ] && echo yes || echo no)"
        ;;
    status)
        echo "MOUNT $BINDIR: $(mountpoint -q "$BINDIR" && findmnt -n -o SOURCE,FSTYPE,OPTIONS "$BINDIR" || echo 'not mounted')"
        if [ -d "$BINDIR" ]; then find "$BINDIR" -maxdepth 1 -type f -printf 'LS %M %u:%g %s %f\n' | sort -k5; fi
        echo "KIT GUIDS: $(kit_guid_pids | tr '\n' ' ')"
        ;;
    *) die "usage: install-bins.sh install|remove|status" ;;
esac
