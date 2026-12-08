#!/bin/bash
# Does `scrypt dec -f` (what qvm-backup-restore runs) honour KDF parameters from an
# unauthenticated chunk header? Tamper logN/p in the 48-byte header, fix the unkeyed
# SHA-256 checksum (bytes 48..63), and look at what scrypt does before it can check the HMAC.
set -u
d=$(mktemp -d /dev/shm/pbv-scrypt.XXXXXX); cd "$d"
echo hello > in
echo pw | taskset -c 5 scrypt enc -t 0.2 -M 67108864 --passphrase dev:stdin-once in good.enc
python3 - <<'PY'
import hashlib, struct
b = bytearray(open("good.enc", "rb").read())
print("original header: logN=%d r=%d p=%d" % (b[7], *struct.unpack(">II", b[8:16])))
b[7] = 20                                   # N = 2^20 -> 128*8*2^20 = 1 GiB of memory
b[12:16] = struct.pack(">I", 2)             # p = 2
b[48:64] = hashlib.sha256(bytes(b[:48])).digest()[:16]
open("evil.enc", "wb").write(b)
PY
echo "--- good file, dec -f:"; echo pw | taskset -c 5 scrypt dec -f -v --passphrase dev:stdin-once good.enc out 2>&1 | head -3; cat out
echo "--- tampered header, dec -f (as restore.py does):"
echo pw | taskset -c 5 /usr/bin/time -f "wall=%es maxrss=%MkB" scrypt dec -f -v --passphrase dev:stdin-once evil.enc out2 2>&1 | head -5
echo "--- tampered header, dec without -f, -M 64MiB:"
echo pw | taskset -c 5 /usr/bin/time -f "wall=%es maxrss=%MkB" scrypt dec -M 67108864 -v --passphrase dev:stdin-once evil.enc out3 2>&1 | head -5
cd /; rm -rf "$d"
