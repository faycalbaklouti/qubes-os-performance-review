#!/bin/bash
# Mutation check of the qubesd-down hardening in f5d9bc9: remove one half of the
# change at a time and run the new test against it.
set -u
I=/srv/qubes-lab/runs/perf-broad-20261208/impl/dom0-desktop
W=$I/wt-mut
rm -rf $W; git -C $I/qubes-desktop-linux-manager worktree prune
git -C $I/qubes-desktop-linux-manager worktree add -q --detach $W f5d9bc9
cd $W
for m in catch-only assign-together-only; do
    git checkout -q -- qui/decorators.py
    python3 - "$m" <<'EOF'
import sys
p = "qui/decorators.py"
s = open(p).read()
if sys.argv[1] == "catch-only":
    # store each value as soon as it is read (no "both or neither")
    pairs = [
        ("cur_storage = self.vm.get_disk_utilization()", "self.cur_storage = self.vm.get_disk_utilization()"),
        ("    cur_storage = 0\n", "    self.cur_storage = 0\n"),
        ("max_storage = self.vm.volumes", "self.max_storage = self.vm.volumes"),
        ("    max_storage = 0\n", "    self.max_storage = 0\n"),
        ("                    # both or neither, if qubesd stops answering in between\n"
         "                    self.cur_storage, self.max_storage = cur_storage, max_storage\n", ""),
    ]
else:
    # no try/except in on_query_tooltip()
    start = s.index("                try:\n                    self.update_tooltip(storage_changed=True)")
    end = s.index("            # let Gtk show the tooltip markup set by update_tooltip()")
    pairs = [(s[start:end], "                self.update_tooltip(storage_changed=True)\n")]
for old, new in pairs:
    assert s.count(old) == 1, old
    s = s.replace(old, new)
open(p, "w").write(s)
EOF
    echo "### mutant $m: $(git diff --stat | tail -1)"
    systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0 -- \
        env PYTHONPATH=$W:$I/qubes-core-admin-client:$I/../../src/qubes-core-qrexec:$I/pydeps \
        timeout 300 xvfb-run -a python3 -m pytest -q -p no:cacheprovider \
        qui/tests/test_domains.py -k qubesd_is_down 2>&1 \
        | grep -E '^E  |^FAILED|[0-9]+ (passed|failed)' | cut -c1-150 | head -4
done
cd $I
git -C $I/qubes-desktop-linux-manager worktree remove --force $W
