#!/usr/bin/env python3
"""Mock of p2f-qwait.py that reads qmock's state directory instead of qubesd.
Same subcommands, options, JSON fields and exit codes as the real helper."""
import argparse
import json
import os
import sys
import time

QUBES = os.path.join(os.environ['MOCK_STATE'], 'qubes')


def read(vm, *path):
    try:
        with open(os.path.join(QUBES, vm, *path)) as f:
            return f.read().strip()
    except OSError:
        return None


ap = argparse.ArgumentParser()
sub = ap.add_subparsers(dest='cmd', required=True)
p = sub.add_parser('preload-ready')
p.add_argument('dvm')
p.add_argument('--count', type=int, default=1)
p.add_argument('--timeout', type=float, default=300)
p.add_argument('--interval', type=float, default=0.1)
p = sub.add_parser('gone')
p.add_argument('vm')
p.add_argument('--timeout', type=float, default=120)
p.add_argument('--interval', type=float, default=0.1)
p = sub.add_parser('events')
p.add_argument('--out', required=True)
p.add_argument('--pidfile')
args = ap.parse_args()

if args.cmd == 'events':
    if args.pidfile:
        with open(args.pidfile, 'w') as f:
            f.write(str(os.getpid()))
    open(args.out, 'a').close()
    while True:
        time.sleep(3600)

start = time.time()
deadline = time.monotonic() + args.timeout
while True:
    if args.cmd == 'preload-ready':
        names = (read(args.dvm, 'features', 'preload-dispvm') or '').split()
        ready = [n for n in names if read(n, 'features', 'preload-dispvm-completed') and read(n, 'state') == 'Paused']
        done, info, events = len(ready) >= args.count, {'dvm': args.dvm, 'names': names, 'ready': ready}, ('preload-ready', 'preload-timeout')
    else:
        done, info, events = not os.path.isdir(os.path.join(QUBES, args.vm)), {'vm': args.vm}, ('gone', 'gone-timeout')
    if done or time.monotonic() >= deadline:
        info.update(event=events[0] if done else events[1], t=time.time(), waited_s=round(time.time() - start, 3))
        print(json.dumps(info))
        sys.exit(0 if done else 2)
    time.sleep(args.interval)
