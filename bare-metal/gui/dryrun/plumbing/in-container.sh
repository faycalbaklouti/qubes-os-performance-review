#!/bin/bash
# Runs inside a Fedora 44 container (dryrun/plumbing/run.sh). Exercises kit/bm-gui.sh with stand-ins for
# ssh and qvm-* that run the remote command strings through bash, so the quoting of every string that
# crosses ssh and qvm-run in "push" is checked, with the real qube-side preflight against the shipped RPM.
set -euo pipefail
dnf -y -q --setopt=install_weak_deps=False install python3 procps-ng util-linux tar rpm cpio > /dev/null
rpm -i --nodeps --noscripts /srpms/qubes-gui-agent-4.3.21-1.fc44.x86_64.rpm
useradd -m user
S=/tmp/plumb/bin
mkdir -p "$S"
cat > "$S/ssh" << 'EOF'
#!/bin/bash
while [ $# -gt 0 ]; do case $1 in -o) shift 2 ;; -*) shift ;; *) break ;; esac; done
shift
printf 'SSH %s\n' "$*" >> /tmp/plumb/ssh.log
exec bash -c "$*"
EOF
cat > "$S/qvm-run" << 'EOF'
#!/bin/bash
user=root
while [ $# -gt 0 ]; do case $1 in -p | --pass-io | --no-gui) shift ;; -u | --user) user=$2; shift 2 ;; *) break ;; esac; done
printf 'QVM-RUN user=%s qube=%s cmd=%s\n' "$user" "$1" "$2" >> /tmp/plumb/qvm-run.log
exec bash -c "$2"
EOF
printf '#!/bin/bash\necho 1\n' > "$S/qvm-features"
printf '#!/bin/bash\nexit 0\n' > "$S/qvm-check"
chmod +x "$S"/*
export PATH=$S:$PATH
cp -a /kit/kit /tmp/k
cd /tmp/k
expect_fail() {
    local want=$1
    shift
    if out=$("$@" 2>&1); then echo "FAIL: '$*' succeeded"; return 1; fi
    if grep -q -- "$want" <<< "$out"; then echo "ok: '$*' refused: $(tail -1 <<< "$out")"; else echo "FAIL: '$*': $out"; return 1; fi
}
echo "### --help"
./bm-gui.sh --help | sed -n '1,4p'
echo "### argument checks"
expect_fail "give the dom0 ssh target" ./bm-gui.sh preflight
expect_fail "bad workload list" ./bm-gui.sh -d root@stub --workloads term,foo push
expect_fail "bad qube name" ./bm-gui.sh -d root@stub -q 'x;rm' push
expect_fail "order must be" ./bm-gui.sh -d root@stub --order CA push
echo "### push (version auto-detected from the qube's RPM database)"
./bm-gui.sh -d root@stub push
echo "### files in the qube layout"
(cd /tmp/perf2bm && find . -type f | sort | head -40)
(cd /tmp/perf2bm/drivers && sha256sum -c SHA256SUMS)
echo "### push with drivers of another version must refuse"
expect_fail "but -v asks for drivers of 4.3.19-1.fc44" ./bm-gui.sh -d root@stub -v 4.3.19-1.fc44 push
echo "### the strings that crossed ssh and qvm-run"
cat /tmp/plumb/ssh.log /tmp/plumb/qvm-run.log
echo "### results directory"
ls -la /tmp/results/root_stub/
echo "PLUMBING-OK"
