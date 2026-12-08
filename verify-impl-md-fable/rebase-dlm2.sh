#!/bin/bash
set -u
R=/srv/qubes-lab/runs/perf-broad-20261208; V=$R/verify-impl-md-fable; S=$V/dlm-new
QREXEC=$R/impl/maintenance/deps/qubes-core-qrexec; GB=$R/impl/dom0-desktop/pydeps; D=$R/impl/dom0-desktop
cd $S
python3 - <<'PYEOF'
import re
p = "qui/tests/test_domains.py"; s = open(p).read()
n = s.count("<<<<<<< ")
s = s.replace('''<<<<<<< HEAD
    def create(*, running=True, guivm="dom0", gui="1", local_name="dom0"):
=======
    def create(*, running=True, guivm="dom0", gui="1", halted=()):
>>>>>>> qui-domains: read the disk usage of a qube when its tooltip is shown
''', '    def create(*, running=True, guivm="dom0", gui="1", local_name="dom0", halted=()):\n')
s = re.sub(r"<<<<<<< HEAD\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", lambda m: m.group(1) + "\n\n" + m.group(2), s, flags=re.S)
open(p, "w").write(s); print("conflict blocks:", n, "left:", s.count("<<<<<<< "))
PYEOF
git add qui/tests/test_domains.py; GIT_COMMITTER_NAME=verifier GIT_COMMITTER_EMAIL=verifier@invalid GIT_EDITOR=true git am --continue >/dev/null 2>&1
git log --oneline origin/main..HEAD | cut -c1-90
PYTHONPATH=$S:$D/qubes-core-admin-client:$QREXEC:$GB timeout 900 xvfb-run -a python3 -m pytest -p no:cacheprovider -q -rf qui/tests 2>&1 | grep -E "^FAILED|^E  |passed|failed" | cut -c1-200 | head
