#!/usr/bin/env python3
# Read-only: subscribe to admin.Events (as dom0 client) and log every event for N seconds.
import asyncio, sys, time, collections
import qubesadmin, qubesadmin.events
dur = float(sys.argv[1])
app = qubesadmin.Qubes()
d = qubesadmin.events.EventsDispatcher(app, enable_cache=False)
cnt = collections.Counter(); t0 = time.time()
def h(subject, event, **kw):
    cnt[(str(subject), event)] += 1
    print(f'{time.time()-t0:8.3f} {subject} {event}', flush=True)
d.add_handler('*', h)
loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
task = loop.create_task(d.listen_for_events())
loop.run_until_complete(asyncio.wait([task], timeout=dur))
print('# total events:', sum(cnt.values()))
for (s, e), n in sorted(cnt.items(), key=lambda kv: -kv[1])[:60]:
    print(f'# {n:4d} {s} {e}')
