#!/usr/bin/python3
# usage: xorgpid.py :N   -> PID of the Xorg process serving display :N
import os
import sys

want = sys.argv[1].encode()
for p in os.listdir('/proc'):
    if not p.isdigit():
        continue
    try:
        argv = open('/proc/%s/cmdline' % p, 'rb').read().split(b'\0')
    except OSError:
        continue
    if argv and os.path.basename(argv[0]) == b'Xorg' and want in argv:
        print(p)
        sys.exit(0)
sys.exit(1)
