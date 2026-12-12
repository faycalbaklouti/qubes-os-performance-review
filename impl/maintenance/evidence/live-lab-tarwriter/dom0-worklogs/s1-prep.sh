# s1 (prep): the request's first lines, verbatim; extras are marked.
# GNU patch is not installed in this dom0 (rpm -q patch: "package patch is not installed"); the request's
# "patch" line runs busybox's patch applet (/usr/sbin/busybox, BusyBox v1.36.1) through this shell function:
command -v patch >/dev/null 2>&1 || patch() { busybox patch "$@"; }
: begin s1; date -u +%FT%T.%3NZ
cd ~/tw-live
sha256sum tarwriter-fastzero.diff   # 9eaea1791c8943d53f503707b8c8d7a2f0820030c8519b022152f593e165f583
rpm -q qubes-core-dom0 qubes-core-admin-client
T=$(python3 -c 'import qubes.tarwriter as t; print(t.__file__)'); echo "$T"
sha256sum "$T" | tee installed.sha
cp "$T" tarwriter.py.stock && cp "$T" tarwriter.py && patch tarwriter.py < tarwriter-fastzero.diff; echo "patch rc=$?"
grep -c zero_buf tarwriter.py.stock tarwriter.py          # expect 0 and 3
: extra, not in the request: keep T for the later steps and hash the two work copies
echo "T=$T" > state.env
sha256sum tarwriter.py.stock tarwriter.py
: end s1; date -u +%FT%T.%3NZ
