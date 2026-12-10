#!/usr/bin/python3
"""Collect perf2fork timing evidence inside a qube.

Run as root from dom0: qvm-run -p -u root VM 'python3 -' < p2f-guest-collect.py
Prints one JSON object. Every '*up' / journal time is seconds since the qube
booted (uptime clock), so a clock step inside the qube cannot distort it.
"""
import glob
import hashlib
import json
import os
import re
import subprocess
import time

FILES = ['/usr/bin/qubes-session', '/etc/xdg/autostart/qubes-qrexec-fork-server.desktop']
TRACE = '/run/perf2fork/trace.log'


def run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def sha256(path):
    try:
        with open(path, 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def read_trace():
    events = []
    with open(TRACE) as f:
        for line in f:
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                events.append({'real': float(parts[0].replace(',', '.')), 'up': float(parts[1]),
                               'event': parts[2], 'pid': int(parts[3])})
            except ValueError:
                continue
    return events


def fork_servers():
    hz = os.sysconf('SC_CLK_TCK')
    found = []
    for proc in glob.glob('/proc/[0-9]*'):
        try:
            with open(proc + '/comm') as f:
                if not f.read().startswith('qrexec-fork-ser'):
                    continue
            with open(proc + '/stat') as f:
                fields = f.read().rsplit(')', 1)[1].split()
            with open(proc + '/status') as f:
                sigign = re.search(r'^SigIgn:\s*([0-9a-fA-F]+)', f.read(), re.M).group(1)
            found.append({'pid': int(proc[6:]), 'ppid': int(fields[1]),
                          'start_up': int(fields[19]) / hz, 'sigign': sigign})
        except (OSError, AttributeError, IndexError, ValueError):
            continue
    return found


def journal():
    keys = {'session_target': None, 'startup_system': None, 'startup_user': None}
    stamps, qrexec, gui = [], [], []
    proc = subprocess.Popen(['journalctl', '-b', '-o', 'json', '--no-pager'],
                            stdout=subprocess.PIPE, text=True, errors='replace')
    for line in proc.stdout:
        try:
            entry = json.loads(line)
            mono = int(entry['__MONOTONIC_TIMESTAMP']) / 1e6
        except (ValueError, KeyError, TypeError):
            continue
        stamps.append(mono)
        msg = entry.get('MESSAGE')
        if not isinstance(msg, str):
            continue
        unit = entry.get('USER_UNIT') or entry.get('UNIT') or ''
        if keys['session_target'] is None and msg.startswith('Reached target') and (
                'qubes-graphical-session' in unit or 'qubes-graphical-session' in msg):
            keys['session_target'] = mono
        if msg.startswith('Startup finished'):
            key = 'startup_system' if str(entry.get('_PID')) == '1' else 'startup_user'
            if keys[key] is None:
                keys[key] = mono
        ident = entry.get('SYSLOG_IDENTIFIER', '')
        if 'qrexec' in ident and re.search(r'StartApp|WaitForSession|WaitForRunningSystem', msg):
            qrexec.append([mono, msg[:200]])
        if ident.startswith('qubes-gui') or 'somebody connected' in msg:
            gui.append([mono, msg[:200]])
    proc.wait(timeout=30)
    keys.update(entries=len(stamps), stamps=stamps, qrexec=qrexec[:100], gui=gui[:50])
    return keys


def gaps(stamps, top=3):
    stamps = sorted(stamps)
    pairs = sorted(((b - a, a, b) for a, b in zip(stamps, stamps[1:])), reverse=True)[:top]
    return [{'len': round(n, 6), 'start': a, 'end': b} for n, a, b in pairs]


def main():
    out = {'schema': 'perf2fork-guest/1', 'hostname': os.uname().nodename,
           'uname': os.uname().release}
    out['clock'] = {'real': time.clock_gettime(time.CLOCK_REALTIME),
                    'boottime': time.clock_gettime(time.CLOCK_BOOTTIME),
                    'monotonic': time.clock_gettime(time.CLOCK_MONOTONIC)}
    try:
        out['trace'] = read_trace()
    except OSError as err:
        out['trace'], out['trace_error'] = [], str(err)
    user = run(['qubesdb-read', '/default-user']).strip() or 'user'
    sock = '/var/run/qubes/qrexec-server.%s.sock' % user
    try:
        out['socket'] = {'path': sock, 'ctime_real': os.stat(sock).st_ctime_ns / 1e9}
    except OSError:
        out['socket'] = {'path': sock, 'missing': True}
    out['forkservers'] = fork_servers()
    try:
        jr = journal()
    except (OSError, subprocess.SubprocessError) as err:
        jr = {'error': str(err), 'stamps': []}
    timeline = jr.pop('stamps') + [e['up'] for e in out['trace']]
    jr['gaps'] = gaps(timeline)
    out['journal'] = jr
    out['files'] = {f: sha256(f) for f in FILES}
    try:
        with open('/usr/lib/perf2fork/MANIFEST') as f:
            out['manifest'] = dict(line.rstrip('\n').split('=', 1) for line in f if '=' in line)
    except OSError:
        out['manifest'] = None
    out['rpm'] = run(['rpm', '-q', 'qubes-gui-agent', 'qubes-core-agent', 'qubes-core-qrexec']).split()
    print(json.dumps(out))


if __name__ == '__main__':
    main()
