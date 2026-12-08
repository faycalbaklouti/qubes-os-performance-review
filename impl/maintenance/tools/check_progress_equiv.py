#!/usr/bin/python3
"""Replay random progress traces through upstream (origin/main) and patched
(working tree) SimpleTerminalBar + MultipleUpdateMultipleProgressBar and
compare, after every event, the per-qube state the updater GUI derives from
the printed lines (handle_err_line logic: int(float(percent)), done status).
Also counts printed lines. Run from the qubes-core-admin-linux work tree."""
import contextlib
import io
import random
import subprocess
import sys
import types
from unittest import mock

sys.path.insert(0, ".")
import vmupdate.update_manager as new  # noqa: E402
from vmupdate.agent.source.status import (  # noqa: E402
    FinalStatus,
    Status,
    StatusInfo,
)

src = subprocess.check_output(
    ["git", "show", "origin/main:vmupdate/update_manager.py"]
)
old = types.ModuleType("vmupdate.update_manager_upstream")
old.__package__ = "vmupdate"
exec(compile(src, "update_manager_upstream.py", "exec"), old.__dict__)


class FakeManager:
    def Value(self, _type, value):
        return types.SimpleNamespace(value=value)

    def Queue(self):
        return None


def make_bars(mod, names, download_only):
    mod.SimpleTerminalBar.reinit_class(download_only)
    with mock.patch("multiprocessing.Manager", FakeManager), mock.patch(
        "multiprocessing.Pool"
    ):
        bars = mod.MultipleUpdateMultipleProgressBar(
            dummy=False,
            output=mod.SimpleTerminalBar,
            max_concurrency=1,
            printer=None,
        )
    for name in names:
        bars.add_bar(name)
    return bars


def feed_one(bars, feed):
    # the body of MultipleUpdateMultipleProgressBar.feeding() for one item
    status_name = feed.status.value
    if feed.status == Status.DONE:
        status_name = feed.info.value
    bars.progress_bars[feed.qname].set_description(
        f"{feed.qname} ({status_name})"
    )
    if feed.status == Status.UPDATING:
        bars._update(feed.qname, feed.info)


def gui_apply(state, text):
    for line in text.splitlines():
        try:
            name, status, info = line.split()
            if status == "updating":
                state[name] = ("updating", int(float(info)))
        except ValueError:
            continue
        if status == "done":
            state[name] = ("done", info)


def run(mod, names, events, download_only, reset_first):
    bars = make_bars(mod, names, download_only)
    state, states, nlines = {}, [], 0
    try:
        for name in reset_first:
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                bars.progress_bars[name].reset()
            gui_apply(state, out.getvalue())
            nlines += out.getvalue().count("\n")
        for feed in events:
            out = io.StringIO()
            with contextlib.redirect_stderr(out):
                feed_one(bars, feed)
            gui_apply(state, out.getvalue())
            nlines += out.getvalue().count("\n")
            states.append(dict(state))
    finally:
        bars.close()
    return states, nlines


rng = random.Random(8122026)
traces = mismatches = 0
lines_old = lines_new = 0
for trace in range(1500):
    n = rng.randint(1, 6)
    names = [f"vm{i}" for i in range(n)]
    qubes = {name: types.SimpleNamespace(name=name) for name in names}
    progress = {name: 0.0 for name in names}
    events = []
    alive = list(names)
    while alive:
        name = rng.choice(alive)
        if rng.random() < 0.03:
            alive.remove(name)
            events.append(
                StatusInfo.done(qubes[name], rng.choice(list(FinalStatus)))
            )
            continue
        step = rng.choice([0.01, 0.01, 0.05, 0.37, 1.0, 2.5, -0.5])
        progress[name] = round(min(max(progress[name] + step, 0.0), 100.0), 2)
        events.append(StatusInfo.updating(qubes[name], progress[name]))
    download_only = rng.random() < 0.2
    reset_first = [names[0]] if rng.random() < 0.3 else []
    s_old, l_old = run(old, names, events, download_only, reset_first)
    s_new, l_new = run(new, names, events, download_only, reset_first)
    traces += 1
    lines_old += l_old
    lines_new += l_new
    if s_old != s_new:
        mismatches += 1
        for i, (a, b) in enumerate(zip(s_old, s_new)):
            if a != b:
                print("MISMATCH trace", trace, "event", i, events[i].qname,
                      events[i].status, events[i].info, a, b)
                break
print(f"traces: {traces}, GUI state differs after some event: {mismatches}, "
      f"printed lines upstream {lines_old}, patched {lines_new}")
