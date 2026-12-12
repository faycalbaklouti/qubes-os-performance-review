#!/usr/bin/env python3
"""One fresh-process measurement of tarwriter.get_sparse_map() on an image.
Usage: bench_scan.py LABEL TARWRITER_PY IMAGE MODE ROUND   (MODE: time|count)"""
import hashlib, importlib.util, json, os, resource, sys, time

label, tw_path, image, mode, rnd = sys.argv[1:6]
spec = importlib.util.spec_from_file_location("tarwriter_under_test", tw_path)
tw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tw)
checked = 0
if mode == "count":
    def counting_range(*args):
        global checked
        r = range(*args)
        checked += len(r)
        return r
    tw.range = counting_range  # module global shadows the builtin, as in test_022
with open(image, "rb") as f:
    r0 = resource.getrusage(resource.RUSAGE_SELF)
    c0, w0 = time.process_time(), time.perf_counter()
    smap = list(tw.get_sparse_map(f))
    w1, c1 = time.perf_counter(), time.process_time()
    r1 = resource.getrusage(resource.RUSAGE_SELF)
rec = {"variant": label, "mode": mode, "round": rnd, "image": os.path.basename(image),
       "size": os.path.getsize(image),
       "tarwriter_sha256": hashlib.sha256(open(tw_path, "rb").read()).hexdigest(),
       "cpu_s": round(c1 - c0, 4), "user_s": round(r1.ru_utime - r0.ru_utime, 4),
       "sys_s": round(r1.ru_stime - r0.ru_stime, 4), "wall_s": round(w1 - w0, 4),
       "map_entries": len(smap), "data_bytes": sum(n for _, n in smap),
       "map_sha256": hashlib.sha256(repr(smap).encode()).hexdigest()}
if mode == "count":
    rec["blocks_checked_one_by_one"] = checked
print(json.dumps(rec), flush=True)
