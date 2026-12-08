#!/usr/bin/python3
"""Adversarial check of proposed-vmupdate-progress-lines.diff.
Usage: t_progress.py  (run with PYTHONPATH=<tree>:<admin-client>)
Drives the real SimpleTerminalBar through the same calls feeding() makes
(set_description + _update) and records stderr lines."""
import io, sys, random, contextlib, json
from vmupdate import update_manager as um

def gui_view(lines, names):
    """What qui/updater/progress_page.py handle_err_line derives: per-row
    (progress int, status)."""
    st = {n: [0, None] for n in names}
    for line in lines:
        try:
            name, status, info = line.split()
            if status == "updating":
                st[name][0] = int(float(info))
        except ValueError:
            continue
        if status == "done" and name in st:
            st[name][0] = 100
            st[name][1] = info
    return st

def run(events, names, download_only=False):
    """events: list of (name, status_text, value_or_None). Returns list of
    line batches (one batch per event)."""
    um.SimpleTerminalBar.reinit_class(download_only)
    bars = {}
    prog = {}
    for n in names:
        bars[n] = um.SimpleTerminalBar(total=100, position=len(bars),
                                       desc=f"{n} (pending)")
        prog[n] = 0
    out = []
    for name, status, val in events:
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            bars[name].set_description(f"{name} ({status})")
            if status == "updating":
                delta = val - prog[name]
                bars[name].update(delta)
                prog[name] += delta
        out.append(buf.getvalue().splitlines())
    return out

def main():
    mode = sys.argv[1]
    if mode == "special":
        for v in sys.argv[2:]:
            try:
                r = run([("a", "updating", 1.0), ("a", "updating", float(v)),
                         ("b", "updating", 5.0), ("b", "done-placeholder", None)],
                        ["a", "b"])
                print(v, "-> OK, lines:", sum(len(x) for x in r),
                      "last a-line:", [l for b in r for l in b if l.startswith("a ")][-1])
            except Exception as e:
                print(v, "-> EXCEPTION", type(e).__name__, e)
    elif mode == "trace":
        seed = int(sys.argv[2])
        rnd = random.Random(seed)
        names = [f"q{i}" for i in range(5)]
        events = []
        cur = {n: 0.0 for n in names}
        alive = set(names)
        while alive:
            n = rnd.choice(sorted(alive))
            r = rnd.random()
            if r < 0.02:
                events.append((n, rnd.choice(["success", "error", "cancelled", "no updates"]), None))
                alive.discard(n)
            elif r < 0.05:
                cur[n] = 0.0  # agent restarts a phase / goes backwards
                events.append((n, "updating", cur[n]))
            else:
                cur[n] = round(min(100.0, cur[n] + rnd.choice([0.01, 0.01, 0.5, 3.3])), 2)
                events.append((n, "updating", cur[n]))
        batches = run(events, names, download_only=(seed % 2 == 1))
        # GUI view after every event
        views = []
        lines = []
        for b in batches:
            lines.extend(b)
            views.append(gui_view(b, names))  # incremental not needed; store cumulative below
        # cumulative view after each event
        st = {n: [0, None] for n in names}
        cum = []
        for b in batches:
            for line in b:
                try:
                    name, status, info = line.split()
                    if status == "updating":
                        st[name][0] = int(float(info))
                except ValueError:
                    continue
                if status == "done" and name in st:
                    st[name] = [100, info]
            cum.append(json.dumps(st, sort_keys=True))
        import hashlib
        print(seed, len(events), "events", sum(len(b) for b in batches), "lines",
              "view-hash", hashlib.sha256("\n".join(cum).encode()).hexdigest()[:16],
              "statuses-seen", sorted({l.split()[1] for b in batches for l in b if l}))

main()
