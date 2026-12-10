#!/usr/bin/env python3
"""Mock guest collection for qube argv[1] of arm argv[2], shaped like the output
of p2f-guest-collect.py, with the arm's real file hashes from $MOCK_VERSION_ENV."""
import json
import os
import random
import shlex
import sys

vm, arm = sys.argv[1], sys.argv[2]
env = {}
with open(os.environ['MOCK_VERSION_ENV']) as f:
    for line in f:
        key, sep, value = line.strip().partition('=')
        if sep and value:
            env[key] = shlex.split(value)[0]
prefix = 'PATCHED' if arm == 'b' else 'STOCK'
target = 5.0 + random.uniform(-0.05, 0.05)
forkserver = target + (0.03 if arm == 'b' else 0.5)
print(json.dumps({
    'schema': 'perf2fork-guest/1', 'hostname': vm,
    'trace': [{'real': 0, 'up': target + 0.01, 'event': 'autostart-start', 'pid': 10},
              {'real': 0, 'up': target + 0.7, 'event': 'autostart-end:0', 'pid': 10},
              {'real': 0, 'up': forkserver + 0.2, 'event': 'probe-start', 'pid': 11}],
    'forkservers': [{'pid': 12, 'ppid': 1, 'start_up': forkserver, 'sigign': '0000000000011000'}],
    'journal': {'session_target': target, 'gaps': []},
    'files': {'/usr/bin/qubes-session': env[prefix + '_QUBES_SESSION_SHA256'],
              '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop': env[prefix + '_DESKTOP_SHA256']},
    'manifest': {'arm': arm, 'overlay': 'overlay'},
    'rpm': ['qubes-gui-agent-4.3.21-1.fc44.x86_64'],
}))
