#!/usr/bin/python3
"""perf2bm (dom0, read-only): compare /var/run/qubes/qmemman-avail-mem with a recomputation.

The recomputation uses the installed qubes.qmemman code (algo.py, and the
SystemState helpers, which the PR does not change) on the current xenstore and
Xen state: last_target is the xenstore target plus the 16 MiB that mem_set()
subtracts when it writes it. Domains the running daemon has excluded
(no_progress) cannot be seen from outside, so they are included here.
Usage: availcmp.py DURATION_S PERIOD_S
Prints: mono file_MiB recomputed_MiB diff_MiB file_age_s
"""
import os
import sys
import time

import qubes.qmemman.algo as algo
import qubes.qmemman.systemstate as ss

AVAIL = "/var/run/qubes/qmemman-avail-mem"


def recompute():
    st = ss.SystemState()
    st.init()
    for domid in st.xs.ls("", "/local/domain") or []:
        if st.xs.read("", "/local/domain/%s/domid" % domid) is None:
            continue
        st.add_domain(domid)
        if st.dom_dict[domid].last_target:
            st.dom_dict[domid].last_target += 16 * 1024 * 1024
    st.refresh_mem_actual()
    for domid, dom in st.dom_dict.items():
        algo.refresh_meminfo_for_domain(dom, st.xs.read("", st.get_xs_path(domid, "meminfo")))
    xenfree = st.get_free_xen_mem()
    return algo.mem_info(xenfree - ss.XEN_FREE_MEM_LEFT, st.dom_dict)["total_available_mem"]


def main():
    dur, period = float(sys.argv[1]), float(sys.argv[2])
    t_end = time.monotonic() + dur
    while time.monotonic() < t_end:
        with open(AVAIL) as f:
            file_val = int(f.read())
        age = time.time() - os.stat(AVAIL).st_mtime
        rec = recompute()
        print("%.3f %d %d %d %.2f" % (time.monotonic(), file_val >> 20, rec >> 20, (file_val - rec) >> 20, age), flush=True)
        time.sleep(period)


main()
