#!/bin/bash
# Container side of run-dryrun.sh. /kit is the forkserver directory (read-only),
# /out collects logs. Prints one RESULT line per check and a final summary.
set -uo pipefail
cd /kit || exit 1
export PYTHONPYCACHEPREFIX=/tmp/pyc
declare -A result
note() { result[$1]=$2; echo "RESULT $1: $2"; }

echo "== installing test tools"
if ! dnf -q -y install --skip-unavailable ShellCheck python3 xorg-x11-server-Xvfb libX11 twm openbox \
        procps-ng diffutils findutils tar rpm gawk util-linux coreutils > /out/dnf.log 2>&1; then
    tail -n 20 /out/dnf.log
fi
command -v python3 > /dev/null || { echo "python3 missing, cannot continue"; tail -n 20 /out/dnf.log; exit 1; }

echo "== bash -n"
st=PASS
while IFS= read -r f; do
    if bash -n "$f"; then echo "ok $f"; else echo "FAIL $f"; st=FAIL; fi
done < <(find kit dryrun build -name '*.sh' 2>/dev/null | sort)
note bash-n "$st"

echo "== shellcheck"
if command -v shellcheck > /dev/null; then
    find kit dryrun build -name '*.sh' 2>/dev/null | sort | xargs shellcheck -x -f gcc > /out/shellcheck.txt 2>&1
    errors=$(grep -c -E ': (error|warning):' /out/shellcheck.txt || true)
    cat /out/shellcheck.txt
    note shellcheck "$([[ $errors == 0 ]] && echo PASS || echo "FAIL ($errors errors/warnings)")"
else
    note shellcheck "NOT RUN (ShellCheck not installable)"
fi

echo "== python compile"
st=PASS
while IFS= read -r f; do
    if python3 -m py_compile "$f"; then echo "ok $f"; else echo "FAIL $f"; st=FAIL; fi
done < <(find kit analysis dryrun -name '*.py' | sort)
note py-compile "$st"

echo "== synthetic data -> p2f-emit.py -> analyze.py"
check_summary() {
    python3 - "$1" "$2" "$3" <<'EOF'
import json, sys
summary, expect, excluded = sys.argv[1], json.loads(sys.argv[2]), int(sys.argv[3])
s = json.load(open(summary))
got = {v['check'].split()[0]: v['verdict'] for v in s['verdicts']}
print('verdicts:', got, 'excluded:', s['excluded'])
sys.exit(0 if got == expect and s['excluded'] == excluded else 1)
EOF
}
for profile in gain regression; do
    rm -f "/out/synth-$profile.jsonl"
    python3 analysis/make-synthetic.py "/out/synth-$profile.jsonl" --profile "$profile" \
        --version-env /out/synth-version.env &&
    python3 analysis/analyze.py --version-env /out/synth-version.env --out "/out/synth-$profile-REPORT.md" \
        --csv "/out/synth-$profile.csv" --summary-json "/out/synth-$profile-summary.json" "/out/synth-$profile.jsonl"
    if [[ $profile == gain ]]; then
        expect='{"V1":"PASS","V2":"PASS","V3":"PASS","V4":"PASS","M1":"PASS","M4":"PASS"}'
    else
        expect='{"V1":"PASS","V2":"FAIL","V3":"PASS","V4":"PASS","M1":"PASS","M4":"PASS"}'
    fi
    if check_summary "/out/synth-$profile-summary.json" "$expect" 3; then
        note "analysis-$profile" PASS
    else
        note "analysis-$profile" FAIL
    fi
done

echo "== X11 window watcher against Xvfb"
Xvfb :99 -screen 0 1280x800x24 -nolisten tcp > /out/xvfb.log 2>&1 &
export DISPLAY=:99
for _ in $(seq 50); do
    python3 kit/dom0/p2f-xwatch.py --check > /dev/null 2>&1 && break
    sleep 0.2
done
if python3 dryrun/xwatch-test.py --label no-wm; then note xwatch-no-wm PASS; else note xwatch-no-wm FAIL; fi
wm=""
if command -v twm > /dev/null; then
    printf 'RandomPlacement\nUsePPosition "on"\nNoTitle\n' > /tmp/twmrc
    twm -f /tmp/twmrc > /out/wm.log 2>&1 &
    wm=twm
elif command -v openbox > /dev/null; then
    openbox > /out/wm.log 2>&1 &
    wm=openbox
fi
if [[ -n $wm ]]; then
    if python3 dryrun/xwatch-test.py --label "$wm" --wait-for-wm; then note xwatch-wm "PASS ($wm)"; else note xwatch-wm "FAIL ($wm)"; fi
else
    note xwatch-wm "NOT RUN (no reparenting window manager installable)"
fi
bad=$(DISPLAY=:42 python3 kit/dom0/p2f-xwatch.py --check 2>&1)
rc=$?
if [[ $rc == 3 && $bad == *'cannot open display'* ]]; then
    note xwatch-bad-display PASS
else
    note xwatch-bad-display "FAIL (rc $rc: $bad)"
fi

echo "== template installer and guest collector in a fake template layout"
if [[ -d build/overlay/stock && -f build/version.env ]]; then
    if bash dryrun/installer-test.sh > /out/installer-test.log 2>&1; then
        note installer PASS
    else
        note installer FAIL
    fi
    cat /out/installer-test.log
else
    note installer "NOT RUN (build/overlay missing)"
fi

echo "== controller and dom0 scripts end to end against a mock dom0"
if [[ -f build/version.env ]]; then
    if bash dryrun/mock-e2e.sh > /out/mock-e2e.log 2>&1; then note mock-e2e PASS; else note mock-e2e FAIL; fi
    tail -n 40 /out/mock-e2e.log
else
    note mock-e2e "NOT RUN (build/version.env missing)"
fi

echo "== summary"
for k in "${!result[@]}"; do echo "$k: ${result[$k]}"; done | sort | tee /out/SUMMARY.txt
