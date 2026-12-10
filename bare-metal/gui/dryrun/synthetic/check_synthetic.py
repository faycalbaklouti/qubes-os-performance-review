#!/usr/bin/python3
# usage: check_synthetic.py OUTDIR   (after make_synthetic.py OUTDIR)
# Runs analyze.py on both synthetic scenarios and checks the verdicts it must reach.
import json
import os
import subprocess
import sys

out = sys.argv[1]
analyze = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'kit', 'analyze.py')
failures = []


def run(name):
    base = os.path.join(out, name)
    md = subprocess.run([sys.executable, analyze, base], check=True, capture_output=True, text=True).stdout
    with open(os.path.join(base, 'RESULTS.md'), 'w') as f:
        f.write(md)
    return md, json.load(open(os.path.join(base, 'results.json')))


def expect(cond, what):
    print('%s: %s' % ('ok' if cond else 'FAIL', what))
    if not cond:
        failures.append(what)


md, js = run('clean')
t = js['table']
expect('SPEED-UP SHOWN' in md, 'clean: headline says SPEED-UP SHOWN')
expect(t['e2e/term']['verdicts']['mechanism'].startswith('ok'), 'clean: e2e/term grant churn removed')
expect(t['e2e/term']['verdicts']['xorg_cpu'].startswith('LOWER'), 'clean: e2e/term Xorg CPU LOWER')
expect(t['e2e/term']['verdicts']['xorg_sys'].startswith('LOWER'), 'clean: e2e/term Xorg kernel LOWER')
expect(t['e2e/gtkimg']['verdicts']['xorg_cpu'].startswith('LOWER'), 'clean: e2e/gtkimg Xorg CPU LOWER')
expect(t['e2e/browser']['verdicts']['xorg_cpu'].startswith('no clear difference'), 'clean: e2e/browser no clear difference')
expect(t['e2e/idle']['verdicts']['same_work'].startswith('n/a'), 'clean: idle has no work check')
expect(t['private/term']['verdicts']['xorg_cpu'].startswith('LOWER'), 'clean: private/term Xorg CPU LOWER')
expect(abs(t['e2e/term']['arms']['stock']['xorg_cpu']['mean'] - 2.45) < 0.1, 'clean: stock term Xorg CPU mean about 2.45 %')
expect(t['e2e/term']['arms']['patched']['churn']['max'] == 0.0, 'clean: patched churn 0')
expect('Possible regressions: none flagged' in md, 'clean: no regression flagged')
expect('- Verdict: **PASS**' in md, 'clean: window-kind check PASS')
expect('RESTORED' in md, 'clean: restore reported')
expect('invalid: 0' in md, 'clean: no invalid windows')

md, js = run('faulty')
t = js['table']
expect('Invalid `e2e-term-2-patched`: loaded driver not verified (match=no)' in md, 'faulty: wrong driver window excluded')
expect('Invalid `e2e-gtkimg-3-patched`: not visible in dom0 (3 colours)' in md, 'faulty: blank dom0 window excluded')
expect(t['e2e/term']['verdicts']['runs'].startswith('INSUFFICIENT'), 'faulty: e2e/term INSUFFICIENT runs')
expect('SPEED-UP SHOWN' not in md, 'faulty: no speed-up claimed')
expect(t['e2e/browser']['verdicts']['same_work'].startswith('NOT SAME WORK'), 'faulty: browser frame-rate drop detected')
expect('frame rate NOT SAME WORK' in md, 'faulty: frame-rate drop listed as a possible regression')
expect('- Verdict: **FAIL**' in md and 'FAIL ARGB depth 32' in md, 'faulty: ARGB window difference fails the window check')
expect('NOT RUN: no RESTORED line' in md, 'faulty: missing restore reported')
print('synthetic check: %s' % ('PASS' if not failures else 'FAIL (%d)' % len(failures)))
sys.exit(1 if failures else 0)
