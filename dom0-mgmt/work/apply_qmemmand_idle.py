import sys

p = sys.argv[1]
s = open(p).read()
old = "    threading.Thread(target=server.serve_forever).start()\n"
new = (
    "    # qmemmand never calls server.shutdown(), so there is no need to wake\n"
    "    # up every 0.5 s (the default poll_interval) to check for it.\n"
    "    threading.Thread(\n"
    "        target=server.serve_forever, kwargs={\"poll_interval\": None}\n"
    "    ).start()\n"
)
assert s.count(old) == 1
open(p, "w").write(s.replace(old, new))
print("patched", p)
