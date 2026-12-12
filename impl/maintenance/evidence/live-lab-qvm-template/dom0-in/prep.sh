#!/bin/bash
# perf2b2-ac qvmtemplate live check, prep: the request's setup commands, run as the normal user.
cd /tmp/perf2b2-ac || exit 1
echo "== PREP start $(date -u +%FT%TZ) as $(id -un)"
rpm -q python3-qubesadmin qubes-core-admin-client rpm tar
qvm-check debian-13-minimal && echo "STOP: already installed"
qvm-check perf2b2-ac-d13min && echo "STOP: perf2b2-ac-d13min exists"
sha256sum -c overlay-4.3.patch.sha256
SP=$(python3 -c 'import os, qubesadmin; print(os.path.dirname(os.path.dirname(qubesadmin.__file__)))')
echo "SP=$SP"
mkdir -p /tmp/qvmt-ab /tmp/qvmt-shim /var/tmp/qvmt-dl
cp -a "$SP/qubesadmin" /tmp/qvmt-ab/
patch -d /tmp/qvmt-ab -p1 --dry-run < overlay-4.3.patch && patch -d /tmp/qvmt-ab -p1 < overlay-4.3.patch; echo "patch rc=$?"
grep -c "'rpm2archive', '-n', '-'" /tmp/qvmt-ab/qubesadmin/tools/qvm_template.py /tmp/qvmt-ab/qubesadmin/tools/qvm_template_postprocess.py
printf '#!/bin/sh\necho "rpm2archive $*" >> /tmp/qvmt-shim/calls.log\nexec /usr/bin/rpm2archive "$@"\n' > /tmp/qvmt-shim/rpm2archive
chmod +x /tmp/qvmt-shim/rpm2archive
echo "== shim"; cat /tmp/qvmt-shim/rpm2archive
echo "== overlay copy vs installed package (diff -rq)"
diff -rq "$SP/qubesadmin" /tmp/qvmt-ab/qubesadmin; echo "diff rc=$?"
sha256sum "$SP/qubesadmin/tools/qvm_template.py" "$SP/qubesadmin/tools/qvm_template_postprocess.py" /tmp/qvmt-ab/qubesadmin/tools/qvm_template.py /tmp/qvmt-ab/qubesadmin/tools/qvm_template_postprocess.py
echo "== module resolution with and without the overlay PYTHONPATH"
env PYTHONPATH=/tmp/qvmt-ab python3 -c 'import qubesadmin.tools.qvm_template as m, qubesadmin.tools.qvm_template_postprocess as p; print(m.__file__); print(p.__file__)'
python3 -c 'import qubesadmin.tools.qvm_template as m; print(m.__file__)'
echo "== PREP end $(date -u +%FT%TZ)"
