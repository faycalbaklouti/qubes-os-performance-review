#!/bin/bash
# Runs inside the dry-run container started by dryrun/run.sh (/g = guid/ read-only, /out = dryrun/out).
set -uo pipefail
dry() {
    echo "DRY $1 $2: ${*:3}"
}
rm -f /etc/yum.repos.d/fedora*.repo
cp /g/build/fedora41-archive.repo /etc/yum.repos.d/
dnf -y -q --setopt=keepcache=True --setopt=install_weak_deps=False install ShellCheck python3-pyflakes \
    xorg-x11-server-Xvfb python3-xlib python3-gobject gtk3 util-linux procps-ng findutils diffutils which > /out/dnf.log 2>&1 ||
    { tail -20 /out/dnf.log; exit 1; }
echo "tools: $(rpm -q ShellCheck python3-pyflakes python3-xlib xorg-x11-server-Xvfb gtk3 python3 | tr '\n' ' ')"

echo "== static checks"
mapfile -t SH < <(find /g/kit /g/build /g/dryrun -name '*.sh' -type f | sort)
mapfile -t PY < <(find /g/kit /g/build /g/dryrun -name '*.py' -type f | sort)
for f in "${SH[@]}"; do
    if out=$(bash -n "$f" 2>&1); then dry PASS "bash -n" "${f#/g/}"; else dry FAIL "bash -n" "${f#/g/}: $out"; fi
    if out=$(cd "$(dirname "$f")" && shellcheck -x --source-path=SCRIPTDIR "$(basename "$f")" 2>&1); then
        dry PASS shellcheck "${f#/g/}"
    else
        dry FAIL shellcheck "${f#/g/}"
        printf '    %s\n' "${out//$'\n'/$'\n'    }"
    fi
done
for f in "${PY[@]}"; do
    if out=$(python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read(), sys.argv[1])' "$f" 2>&1); then
        dry PASS py-compile "${f#/g/}"
    else
        dry FAIL py-compile "${f#/g/}: $out"
    fi
    if out=$(python3 -m pyflakes "$f" 2>&1); then dry PASS pyflakes "${f#/g/}"; else dry FAIL pyflakes "${f#/g/}"; printf '    %s\n' "${out//$'\n'/$'\n'    }"; fi
done

echo "== X: xq.py against a fake qubes-guid window, evwin.py, clip.py (Xvfb, no window manager)"
NO_AT_BRIDGE=1 python3 /g/dryrun/xtest.py

echo "== nslaunch.sh and detach.sh"
bash /g/dryrun/ns-test.sh

echo "== counters.py, irqs_named, agent.sh irq against fake interrupt tables"
bash /g/dryrun/counters-test.sh

echo "== abline.py + analyze.py on synthetic results"
python3 /g/dryrun/synth.py /tmp/synth

echo "== guid-ab.sh: options, binaries check, analyze"
bash /g/dryrun/driver-test.sh
