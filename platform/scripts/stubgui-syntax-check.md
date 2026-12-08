How the stubdomain GUI patches were syntax-checked (2026-12-08):
1. Sparse shallow clones of github.com/qemu/qemu at v9.0.2 and v11.1.3 (include/, qapi/, scripts/qapi*, trace files).
2. The qapi/ui.json and include/ui/* parts of Qubes 0004-QubesGUI-display-options.patch applied with patch -p1
   (release4.3 version on 9.0.2, main version on 11.1.3; quilt in the real build also allows fuzz).
3. python3 scripts/qapi-gen.py -o build/qapi -b qapi/qapi-schema.json
4. build/config-host.h = minimal stand-in (CONFIG_POSIX, CONFIG_LINUX, HOST_X86_64, CONFIG_IOVEC, version macros),
   build/config-poison.h = empty.
5. qubes-keycode2scancode.c generated with gui-agent-qemu/gen-keycode2scancode of the matching commit;
   gui agent include/ of 397b35c (release4.3) or 9c7c030 (main); qubes-gui-common/include; qubes-core-vchan-xen/vchan.
6. gcc 13 -fsyntax-only -std=gnu11 -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-missing-field-initializers -Werror -D_GNU_SOURCE
   with glib-2.0 and pixman-1 cflags.
Not a build of the stubdomain: no code generation, no link, not run.
