
set -u
R=/srv/qubes-lab/runs/perf2-bm-20261210/qmemman
B=$R/overlay-build; rm -rf "$B"; mkdir -p "$B/installed" "$B/patched"
cd "$B"
# copy out dom0's installed package (no __pycache__)
$R/bin/d0 'cd /usr/lib/python3.13/site-packages && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py && tar --exclude=__pycache__ -cf - qubes | gzip -n' > dom0-installed-qubes.tgz.stream 2> copyout.err
# first lines of the stream are the sha256 lines? no: sha256sum prints to stdout before tar; split them
python3 - <<'EOF'
import re
b=open('dom0-installed-qubes.tgz.stream','rb').read()
i=b.find(b'\x1f\x8b')
open('dom0-sha256.txt','wb').write(b[:i]); open('dom0-installed-qubes.tgz','wb').write(b[i:])
EOF
rm dom0-installed-qubes.tgz.stream
cat dom0-sha256.txt; cat copyout.err
tar -xzf dom0-installed-qubes.tgz -C installed
echo "== AWS side sha256 of extracted installed files"
(cd installed && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py) | tee aws-installed-sha256.txt
diff <(sort dom0-sha256.txt) <(sort aws-installed-sha256.txt) && echo COPYOUT_SHA_MATCH
cp -a installed/qubes patched/
patch -p1 --no-backup-if-mismatch -d patched < $R/kit/0001-qmemman-do-not-re-balance-surplus-on-every-meminfo-u.patch > patch-apply.log 2>&1; echo "patch rc=$?"; cat patch-apply.log
(cd patched && sha256sum qubes/qmemman/systemstate.py qubes/tools/qmemmand.py qubes/tests/qmemman.py) | tee patched-sha256.txt
grep -q '^5e638f387f7d10b8759c38a403edbc3db9eaa8c3b126c28866fe7400200a39dc  qubes/qmemman/systemstate.py' patched-sha256.txt && grep -q '^ba21c619a69f708e3c0b8243ccb73a9d23d55d4b9065dbbc7a2f003047d0edb9  qubes/tools/qmemmand.py' patched-sha256.txt && echo PATCHED_SHA_EXPECTED
cmp patched/qubes/qmemman/systemstate.py $R/kit/overlay-from-lab/patched/qubes/qmemman/systemstate.py && cmp patched/qubes/tools/qmemmand.py $R/kit/overlay-from-lab/patched/qubes/tools/qmemmand.py && echo BYTE_IDENTICAL_TO_LAB
diff -rq installed patched
sha256sum $R/kit/0001-*.patch dom0-installed-qubes.tgz
