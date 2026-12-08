#!/bin/bash
# Pre-fix vs post-fix test of the per-cycle warning rate limit in qubes-pw-module.c.
# Builds tests/test-xrun-log.c against the upstream module (pre-fix) and the
# patched module (post-fix) with -Wall -Wextra -Werror -fsanitize=address,undefined.
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208
T=/srv/qubes-lab/runs/perf-broad-20261208/verify-audio-fable/tests-copy
P=$R/audio/patches/qubes-gui-agent-linux/0001-pipewire-rate-limit-per-cycle-underrun-overrun-warni.patch
CFLAGS="$(pkg-config --cflags libpipewire-0.3) -I$R/src/qubes-core-vchan-xen/vchan -I$R/src/qubes-core-qubesdb/include \
 -fno-strict-aliasing -fno-strict-overflow -fno-delete-null-pointer-checks -Wall -Wextra -Werror \
 -Wno-missing-field-initializers -Wno-unused-parameter -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all"
LDFLAGS="-Wl,--wrap=pw_stream_dequeue_buffer,--wrap=pw_stream_queue_buffer,--wrap=pw_stream_is_driving $(pkg-config --libs libpipewire-0.3) -lm"
cp "$R/src/qubes-gui-agent-linux/pipewire/qubes-pw-module.c" "$T/prefix/qubes-pw-module.c"
cp "$T/prefix/qubes-pw-module.c" "$T/postfix/qubes-pw-module.c"
patch -s -p2 -d "$T/postfix" < "$P" || { echo "patch failed"; exit 1; }
echo "== module (patched) compiles with the upstream Makefile flags (-Werror):"
gcc $(pkg-config --cflags libpipewire-0.3) -I$R/src/qubes-core-vchan-xen/vchan -I$R/src/qubes-core-qubesdb/include \
  -fno-strict-aliasing -fno-strict-overflow -fno-delete-null-pointer-checks -fPIC -Wall -Wextra -Werror \
  -Wno-missing-field-initializers -Wno-unused-parameter -ggdb -O2 -c -o "$T/postfix/module.o" "$T/postfix/qubes-pw-module.c" \
  && echo "   OK"
for v in prefix postfix; do
  echo "== $v"
  gcc $CFLAGS -I"$T/$v" -o "$T/$v/test-xrun-log" "$T/test-xrun-log.c" $LDFLAGS || { echo "   BUILD FAILED"; continue; }
  ASAN_OPTIONS=detect_leaks=1 "$T/$v/test-xrun-log"; echo "   exit=$?"
done
rm -f "$T/postfix/module.o"
