#!/bin/bash
# Host side of the qubes-guid build (no container): pins the Qubes keys, downloads the dom0
# qubes-gui-daemon RPM and SRPM (sha256 checked against the repository metadata), mirrors the
# qubes-gui-daemon git repository, verifies the signed tag, and exports the tag as a tarball.
#
# usage: build/fetch.sh [VERSION-RELEASE]      default 4.3.20-1.fc41 (the dom0 package on the host)
# Output: build/cache/rpms/, build/keys/, build/work/<ver>/ (git archive, tag check), build/logs/fetch-<ver>.log
set -euo pipefail
B=$(cd "$(dirname "$0")" && pwd)
VR=${1:-4.3.20-1.fc41}
VER=${VR%%-*}
TAG=v$VER
QMSK_FPR=427F11FD0FAA4B080123F01CDDFA1A3E36879494
CACHE=$B/cache
W=$B/work/$VR
mkdir -p "$CACHE/rpms" "$B/keys" "$B/logs" "$W"
exec > >(tee "$B/logs/fetch-$VR.log") 2>&1
log() { printf '[fetch %s] %s\n' "$(date -u +%H:%M:%S)" "$*"; }
die() { log "ERROR: $*"; exit 1; }

log "keys: Qubes master key pinned to $QMSK_FPR"
GH=$(mktemp -d)
trap 'rm -rf "$GH"' EXIT
export GNUPGHOME=$GH
for k in qubes-master-signing-key qubes-release-4.3-signing-key qubes-developers-keys; do
    [ -s "$B/keys/$k.asc" ] || curl -fsSL --retry 3 -o "$B/keys/$k.asc" "https://keys.qubes-os.org/keys/$k.asc"
done
gpg --batch --quiet --import "$B/keys/qubes-master-signing-key.asc" 2> /dev/null
gpg --batch --with-colons --fingerprint | grep -q "^fpr:::::::::$QMSK_FPR:" || die "master key fingerprint mismatch"
gpg --batch --quiet --import "$B/keys/qubes-release-4.3-signing-key.asc" "$B/keys/qubes-developers-keys.asc" 2> /dev/null
certified() {
    gpg --batch --with-colons --check-signatures "$1" 2> /dev/null | grep -q "^sig:!:[^:]*:[^:]*:${QMSK_FPR:24}:"
}
REL_FPR=$(gpg --batch --with-colons --show-keys "$B/keys/qubes-release-4.3-signing-key.asc" | awk -F: '$1 == "fpr" { print $10; exit }')
certified "$REL_FPR" || die "release 4.3 key $REL_FPR is not certified by the master key"
echo "$REL_FPR (certified by the Qubes Master Signing Key $QMSK_FPR)" > "$B/keys/qubes-release-4.3-signing-key.asc.fpr"
log "release 4.3 key $REL_FPR: certified by the master key"
sha256sum "$B"/keys/*.asc | sed 's/^/[keys] /'

log "repository versions (dom0/fc41)"
python3 "$B/repoquery.py" list qubes-gui-daemon qubes-gui-dom0 qubes-libvchan-xen xen-libs | tee "$W/repo-versions.txt"
log "download qubes-gui-daemon-$VR (src, x86_64)"
python3 "$B/repoquery.py" fetch "$CACHE/rpms" qubes-gui-daemon "$VR" src,x86_64 | tee "$W/provenance.txt"
python3 "$B/repoquery.py" fetch "$CACHE/rpms" qubes-gui-daemon-debuginfo "$VR" x86_64 | tee -a "$W/provenance.txt"

log "git: mirror https://github.com/QubesOS/qubes-gui-daemon"
G=$CACHE/qubes-gui-daemon.git
[ -d "$G" ] || git clone -q --mirror https://github.com/QubesOS/qubes-gui-daemon.git "$G"
git --git-dir="$G" fetch -q --prune origin '+refs/heads/*:refs/heads/*' '+refs/tags/*:refs/tags/*'
COMMIT=$(git --git-dir="$G" rev-parse "$TAG^{commit}")
log "$TAG = $COMMIT (tag object $(git --git-dir="$G" rev-parse "$TAG"), type $(git --git-dir="$G" cat-file -t "$TAG"))"
for b in main release4.3; do
    echo "branch $b = $(git --git-dir="$G" rev-parse "refs/heads/$b") (contains $TAG: $(git --git-dir="$G" merge-base --is-ancestor "$COMMIT" "refs/heads/$b" && echo yes || echo no))"
done | tee "$W/branches.txt"
git --git-dir="$G" log --oneline "$TAG..refs/heads/release4.3" -- gui-common include gui-daemon/Makefile | sed 's/^/release4.3 after tag: /' | tee -a "$W/branches.txt"
if git --git-dir="$G" verify-tag --raw "$TAG" > "$W/tag-verify.txt" 2>&1; then
    SIGNER=$(sed -n 's/^\[GNUPG:\] VALIDSIG \([0-9A-F]*\) .* \([0-9A-F]*\)$/\2/p' "$W/tag-verify.txt" | head -1)
    SIGNER=${SIGNER:-$(sed -n 's/^\[GNUPG:\] VALIDSIG \([0-9A-F]*\).*/\1/p' "$W/tag-verify.txt" | head -1)}
    if certified "$SIGNER"; then
        TAGSIG="verified: good signature by key $SIGNER, which the Qubes Master Signing Key certifies"
    else
        TAGSIG="good signature by key $SIGNER, but that key is NOT certified by the master key"
    fi
else
    TAGSIG="NOT verified: $(grep -m1 -E 'ERRSIG|BADSIG|NO_PUBKEY|error' "$W/tag-verify.txt" || echo 'git verify-tag failed')"
fi
log "tag signature: $TAGSIG"
git --git-dir="$G" show -s --format='commit %H%nauthor %an <%ae> %aI%ncommitter %cn <%ce> %cI%n%s' "$COMMIT" > "$W/tag-commit.txt"
git --git-dir="$G" show "$COMMIT:version" > "$W/tag-version-file.txt"
[ "$(cat "$W/tag-version-file.txt")" = "$VER" ] || die "version file at $TAG says $(cat "$W/tag-version-file.txt"), not $VER"
git --git-dir="$G" archive --format=tar --prefix="qubes-gui-daemon-$VER/" "$TAG" > "$W/git-$TAG.tar"
{
    echo "SOURCE_TAG=\"$TAG\""
    echo "SOURCE_COMMIT=\"$COMMIT\""
    echo "SOURCE_TAG_SIGNATURE=\"$TAGSIG\""
    echo "RELEASE_KEY_FPR=\"$REL_FPR\""
    echo "MASTER_KEY_FPR=\"$QMSK_FPR\""
    echo "FETCHED_AT=\"$(date -u +%FT%TZ)\""
} > "$W/source.env"
cat "$W/source.env"
log "done: $W"
