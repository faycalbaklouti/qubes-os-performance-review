#!/usr/bin/env python3
"""Mock of p2f-xwatch.py: a 'window' is a qube name that qmock's qvm-run appends
to $MOCK_STATE/windows.log. Same command line and JSON lines as the real one."""
import argparse
import json
import os
import re
import sys
import time

ap = argparse.ArgumentParser()
ap.add_argument('--vm-regex', default='.')
ap.add_argument('--timeout', type=float, default=120)
ap.add_argument('--check', action='store_true')
args = ap.parse_args()
if args.check:
    print(json.dumps({'event': 'ok'}))
    sys.exit(0)
log = os.path.join(os.environ['MOCK_STATE'], 'windows.log')
offset = os.path.getsize(log) if os.path.exists(log) else 0
print(json.dumps({'event': 'ready', 't': time.time()}), flush=True)
wanted = re.compile(args.vm_regex)
ignored = []
deadline = time.monotonic() + args.timeout
while time.monotonic() < deadline:
    if os.path.exists(log):
        with open(log) as f:
            f.seek(offset)
            names = f.read().split()
        for name in names:
            if wanted.search(name):
                print(json.dumps({'event': 'map', 't': time.time(), 'vm': name, 'window': '0x1',
                                  'mapped': '0x1', 'override_redirect': False, 'title': 'mock',
                                  'ignored': ignored}), flush=True)
                sys.exit(0)
            if name not in ignored:
                ignored.append(name)
    time.sleep(0.05)
print(json.dumps({'event': 'timeout', 't': time.time(), 'ignored': ignored}), flush=True)
sys.exit(2)
