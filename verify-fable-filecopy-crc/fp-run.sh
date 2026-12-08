#!/bin/bash
# inputs for the footprint model: all generated or read-only system files, at most 4 MiB each
set -u
V=/srv/qubes-lab/runs/perf-broad-20261208/verify-fable-filecopy-crc; D=$V/fpdata; mkdir -p $D; cd $V
gcc -O2 -Wall -Wextra -Werror fp.c -o fp || exit 1
head -c 2097152 /dev/zero > $D/zeros
head -c 2097152 /dev/urandom > $D/random
cat /usr/share/common-licenses/* /usr/share/doc/*/copyright 2>/dev/null | head -c 2097152 > $D/english-text
find ../src/qubes-linux-utils ../src/qubes-core-agent-linux -name '*.c' -o -name '*.py' | sort | xargs cat 2>/dev/null | head -c 2097152 > $D/source-code
head -c 2097152 /usr/bin/python3 > $D/elf-binary
gzip -c $D/english-text $D/source-code $D/elf-binary | head -c 2097152 > $D/gzip-data
python3 - "$D" <<'PY'
import struct, sys, random
d = sys.argv[1]; random.seed(1)
open(d + '/int64-small', 'wb').write(b''.join(struct.pack('<q', random.randrange(0, 100000)) for _ in range(262144)))
open(d + '/float64', 'wb').write(b''.join(struct.pack('<d', random.gauss(20.0, 5.0)) for _ in range(262144)))
open(d + '/cyrillic-utf8', 'wb').write(''.join(random.choice('абвгдежзиклмнопрстуфхцчшщыьэюя  ,.\n') for _ in range(1100000)).encode()[:2097152])
open(d + '/hex-digits', 'wb').write(''.join(random.choice('0123456789abcdef') for _ in range(2097152)).encode())
open(d + '/period4-word', 'wb').write(b'\x12\x34\x56\x78' * 524288)
open(d + '/ff-bytes', 'wb').write(b'\xff' * 2097152)
PY
for f in zeros ff-bytes period4-word int64-small float64 hex-digits english-text cyrillic-utf8 source-code elf-binary gzip-data random; do
  for seed in 0x2144df1c; do ./fp $D/$f $seed; done
done
