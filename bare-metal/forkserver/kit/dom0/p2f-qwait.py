#!/usr/bin/python3
"""dom0 helper for the perf2fork kit, using the Qubes admin API.

  preload-ready DVM [--count N]   wait until DVM has N preloaded disposables that
                                  are completed and paused (4.3 features
                                  preload-dispvm / preload-dispvm-completed)
  gone VM                         wait until a qube no longer exists
  events --out FILE               append selected qubesd events with dom0
                                  timestamps until killed

Waits print one JSON line and exit 0 when done, 2 on timeout.
"""
import argparse
import asyncio
import json
import os
import sys
import time

import qubesadmin
import qubesadmin.exc

KEEP_EVENTS = {
    'domain-add', 'domain-delete', 'domain-start', 'domain-start-failed',
    'domain-paused', 'domain-unpaused', 'domain-shutdown',
    'domain-preload-dispvm-used',
}
KEEP_PREFIXES = ('domain-feature-set:preload-dispvm', 'domain-feature-delete:preload-dispvm')


def fresh_domains(app):
    app.domains.refresh_cache(force=True)
    return app.domains


def preload_state(app, dvm_name):
    domains = fresh_domains(app)
    names = (domains[dvm_name].features.get('preload-dispvm', '') or '').split()
    state = []
    for name in names:
        if name not in domains:
            state.append({'name': name, 'exists': False})
            continue
        vm = domains[name]
        try:
            state.append({
                'name': name,
                'completed': bool(vm.features.get('preload-dispvm-completed', None)),
                'paused': vm.is_paused(),
            })
        except qubesadmin.exc.QubesException as err:
            state.append({'name': name, 'error': str(err)})
    return names, state


def wait_until(check, timeout, interval):
    start = time.time()
    deadline = time.monotonic() + timeout
    while True:
        done, info = check()
        if done or time.monotonic() >= deadline:
            info.update(t=time.time(), waited_s=round(time.time() - start, 3))
            return (0 if done else 2), info
        time.sleep(interval)


def cmd_preload_ready(args):
    app = qubesadmin.Qubes()

    def check():
        names, state = preload_state(app, args.dvm)
        ready = [s['name'] for s in state if s.get('completed') and s.get('paused')]
        return len(ready) >= args.count, {'dvm': args.dvm, 'names': names, 'ready': ready, 'state': state}

    rc, info = wait_until(check, args.timeout, args.interval)
    info['event'] = 'preload-ready' if rc == 0 else 'preload-timeout'
    print(json.dumps(info))
    return rc


def cmd_gone(args):
    app = qubesadmin.Qubes()
    rc, info = wait_until(lambda: (args.vm not in fresh_domains(app), {'vm': args.vm}),
                          args.timeout, args.interval)
    info['event'] = 'gone' if rc == 0 else 'gone-timeout'
    print(json.dumps(info))
    return rc


def cmd_events(args):
    import qubesadmin.events
    if args.pidfile:
        with open(args.pidfile, 'w') as f:
            f.write(str(os.getpid()))
    app = qubesadmin.Qubes()
    dispatcher = qubesadmin.events.EventsDispatcher(app)
    out = open(args.out, 'a', buffering=1)

    def handler(subject, event, **kwargs):
        if event in KEEP_EVENTS or event.startswith(KEEP_PREFIXES):
            out.write(json.dumps({
                't': time.time(),
                'subject': None if subject is None else str(subject),
                'event': event,
                'kw': {k: str(v) for k, v in kwargs.items()},
            }) + '\n')

    dispatcher.add_handler('*', handler)
    asyncio.run(dispatcher.listen_for_events())
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('preload-ready')
    p.add_argument('dvm')
    p.add_argument('--count', type=int, default=1)
    p.add_argument('--timeout', type=float, default=300)
    p.add_argument('--interval', type=float, default=0.25)
    p.set_defaults(func=cmd_preload_ready)
    p = sub.add_parser('gone')
    p.add_argument('vm')
    p.add_argument('--timeout', type=float, default=120)
    p.add_argument('--interval', type=float, default=0.25)
    p.set_defaults(func=cmd_gone)
    p = sub.add_parser('events')
    p.add_argument('--out', required=True)
    p.add_argument('--pidfile')
    p.set_defaults(func=cmd_events)
    args = ap.parse_args()
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
