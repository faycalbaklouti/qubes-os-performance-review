#!/usr/bin/python3
"""Simulate the progress path of `qubes-vm-update --just-print-progress`
(used by the Qubes Update GUI) with the upstream vmupdate code.

N worker processes each push TICKS StatusInfo.updating() items into the real
MultipleUpdateMultipleProgressBar.status_notifier (multiprocessing.Manager
queue), as QubeConnection._collect_stderr() does for every progress line the
agent prints (the agent prints a line whenever the rounded-to-0.01 percentage
grows, i.e. up to 10000 lines per qube). The main process runs the real
feeding() loop with SimpleTerminalBar output. We count the lines written to
stderr (what the GUI has to parse) and then replay them through a copy of
ProgressPage.handle_err_line() from qubes-desktop-linux-manager, counting
GLib.idle_add() calls.

Usage: bench_progress.py N TICKS [patched]
"""
import io
import multiprocessing
import os
import re
import resource
import sys
import time

sys.path.insert(0, os.environ["ADMIN_LINUX_SRC"])
sys.path.insert(0, os.environ["ADMIN_CLIENT_SRC"])

from vmupdate import update_manager as um  # noqa: E402
from vmupdate.agent.source.status import StatusInfo, FinalStatus  # noqa


class FakeQube:
    def __init__(self, name):
        self.name = name


def producer(queue, name, ticks):
    qube = FakeQube(name)
    queue.put(StatusInfo.updating(qube, 0.0))
    for k in range(1, ticks + 1):
        queue.put(StatusInfo.updating(qube, round(k * 100.0 / ticks, 2)))
    queue.put(StatusInfo.done(qube, FinalStatus.SUCCESS))


class LineSink(io.StringIO):
    pass


def patch_simple_terminal_bar(integer):
    """Candidate fix: print only the bar that changed, and only if its
    printed line changed (the GUI parses lines independently, by qube name).
    With integer=True additionally print whole percents (the GUI only uses
    int(float(info)))."""
    cls = um.SimpleTerminalBar

    def _emit(self):
        line = str(self)
        if line and line != getattr(self, "_last_line", None):
            self._last_line = line
            print(line, file=sys.stderr, flush=True)

    def reset(self, total=None):
        if total is not None:
            self.total = total
        self.progress = None
        _emit(self)

    def update(self, progress):
        if self.progress is None:
            self.progress = 0.0
        self.progress += progress
        _emit(self)

    def set_description(self, desc):
        self.desc = desc
        _emit(self)

    orig_str = cls.__str__

    def __str__(self):
        s = orig_str(self)
        # GUI uses int(float(info)) only: print integer percent
        name_status_info = s.split(" ")
        if len(name_status_info) == 3 and name_status_info[1] == "updating":
            try:
                return "%s updating %d" % (name_status_info[0],
                                           int(float(name_status_info[2])))
            except ValueError:
                return s
        return s

    cls.reset = reset
    cls.update = update
    cls.set_description = set_description
    if integer:
        cls.__str__ = __str__


def gui_replay(lines, names):
    """Copy of qui/updater/progress_page.py ProgressPage.handle_err_line()
    with GLib.idle_add replaced by a counter (the GTK work itself is not
    counted)."""
    idle_calls = 0

    class Row:
        def __init__(self):
            self.p = 0

        def get_update_progress(self):
            return self.p

    rows = {n: Row() for n in names}

    def idle_add(fn, *args):
        nonlocal idle_calls
        idle_calls += 1
        fn(*args)

    def _sanitize_line(untrusted_line: bytes) -> str:
        ansi_escape = re.compile(r"(\x9B|\x1B\[)[0-?]*[ -/]*[@-~]")
        return ansi_escape.sub("", untrusted_line.decode())

    def set_row(row, v):
        row.p = v

    def handle_err_line(untrusted_line):
        line = _sanitize_line(untrusted_line)
        try:
            name, status, info = line.split()
            if status == "updating":
                progress = int(float(info))
                idle_add(set_row, rows[name], progress)
                total = sum(r.get_update_progress() for r in rows.values()) \
                    / len(rows)
                idle_add(lambda t: None, total)
        except ValueError:
            return
        try:
            if status == "done":
                idle_add(set_row, rows[name], 100)
                idle_add(lambda s: None, info)
        except KeyError:
            return

    c0 = time.process_time()
    for ln in lines:
        handle_err_line(ln)
    return idle_calls, time.process_time() - c0


def main():
    n, ticks = int(sys.argv[1]), int(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else "upstream"
    patched = mode != "upstream"
    if patched:
        patch_simple_terminal_bar(integer=(mode == "patched-int"))
    um.SimpleTerminalBar.reinit_class(False)
    pb = um.MultipleUpdateMultipleProgressBar(
        dummy=False, output=um.SimpleTerminalBar, max_concurrency=n,
        printer=None)
    names = ["qube%02d" % i for i in range(n)]
    real_stderr = sys.stderr
    sink = LineSink()
    sys.stderr = sink
    for name in names:
        pb.add_bar(name)
    procs = [multiprocessing.Process(target=producer,
                                     args=(pb.status_notifier, name, ticks))
             for name in names]
    t0 = time.monotonic()
    c0 = time.process_time()
    for p in procs:
        p.start()
    pb.feeding()
    c1 = time.process_time()
    t1 = time.monotonic()
    for p in procs:
        p.join()
    pb.pool.close()
    pb.pool.join()
    pb.close()
    sys.stderr = real_stderr
    data = sink.getvalue().encode()
    if os.environ.get("DUMP_LINES"):
        with open(os.environ["DUMP_LINES"], "wb") as f:
            f.write(data)
    lines = data.splitlines(keepends=True)
    idle, gui_cpu = gui_replay(lines, names)
    print(f"{mode} qubes={n} ticks/qube={ticks}"
          f" items={n*(ticks+2)} stderr_lines={len(lines)}"
          f" bytes={len(data)} feeding_cpu={c1-c0:.2f}s wall={t1-t0:.2f}s"
          f" gui_idle_add={idle} gui_parse_cpu={gui_cpu:.2f}s",
          flush=True)


if __name__ == "__main__":
    main()
