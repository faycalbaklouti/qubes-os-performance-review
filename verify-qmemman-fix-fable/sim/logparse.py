# qmemman-fix: parser for the qmemman debug log attached to QubesOS/qubes-issues#11121
# (qmemman2.log, R4.3 qubes-core-dom0 4.3.53, real hardware, 88 s, "-vvvv").
# Extracts the initial state, the meminfo events, mem-set calls and the dom_dict snapshots
# that every balance() call prints.  Used by replay11121.py and loganalysis.py.
import ast
import datetime
import re

TS = re.compile(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),(\d{3}) (\S+)\[\d+\]: (.*)")


def ts_of(m):
    return (datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
            + int(m.group(2)) / 1000.0)


def parse(path, start="00:29:57"):
    """Return dict with init (xen_free_mem, dom_dict) at the first mem_info() after
    `start`, the list of meminfo events after that point, mem-set calls, balance snapshots,
    wait-loop sleeps and significance decisions (all with absolute timestamps)."""
    out = dict(init=None, t_init=None, events=[], memsets=[], snaps=[], sleeps=[],
               sig=[], t_end=None, t_first=None)
    started = False
    for line in open(path, errors="replace"):
        m = TS.match(line)
        if not m:
            continue
        t = ts_of(m)
        out["t_first"] = out["t_first"] or t
        out["t_end"] = t
        msg = m.group(4)
        if not started:
            if m.group(1)[11:19] >= start and msg.startswith("mem_info(xen_free_mem="):
                mm = re.match(r"mem_info\(xen_free_mem=(-?\d+), dom_dict=(\{.*\})\)", msg)
                out["init"] = (int(mm.group(1)), ast.literal_eval(mm.group(2)))
                out["t_init"] = t
                started = True
            continue
        mm = re.match(r"refresh_meminfo\(domid=(\d+), untrusted_meminfo_key=b'(\d+)'\)", msg)
        if mm:
            out["events"].append((t, mm.group(1), int(mm.group(2))))
            continue
        mm = re.match(r"mem-set domain (\d+) to (\d+)", msg)
        if mm:
            out["memsets"].append((t, mm.group(1), int(mm.group(2))))
            continue
        mm = re.match(r"balance\(xen_free_mem=(-?\d+), dom_dict=(\{.*\})\)", msg)
        if mm:
            out["snaps"].append((t, int(mm.group(1)), ast.literal_eval(mm.group(2))))
            continue
        mm = re.match(r"do_balance dom='(\d+)' sleeping ntries=(\d+)", msg)
        if mm:
            out["sleeps"].append((t, mm.group(1), int(mm.group(2))))
            continue
        mm = re.match(r"is_balance_req_significant return (True|False)", msg)
        if mm:
            out["sig"].append((t, mm.group(1) == "True"))
    return out
