import hashlib
import sys

PATH = "./kit/analyze.py"

EDITS = [
    (
        "    headline = table.get(('e2e', 'term'), {}).get('verdicts')\n",
        "    wc = wincheck(base)\n"
        "    headline = table.get(('e2e', 'term'), {}).get('verdicts')\n",
    ),
    (
        "        speedup = headline['runs'].startswith('ok') and headline['same_work'].startswith('ok') and \\\n"
        "            headline['mechanism'].startswith('ok') and headline['xorg_cpu'].startswith('LOWER')\n"
        "        churn_only = headline['runs'].startswith('ok') and headline['mechanism'].startswith('ok')\n"
        "        if speedup:\n"
        "            out.append('- SPEED-UP SHOWN: in the real GUI session on this machine, the patched driver used less qube '\n"
        "                       'Xorg CPU for the terminal load (%+.0f%%), with the same work and no transient grants.'\n"
        "                       % headline['xorg_cpu_change'])\n"
        "        elif churn_only:\n",
        "        cpu_lower = headline['runs'].startswith('ok') and headline['same_work'].startswith('ok') and \\\n"
        "            headline['mechanism'].startswith('ok') and headline['xorg_cpu'].startswith('LOWER')\n"
        "        churn_only = headline['runs'].startswith('ok') and headline['mechanism'].startswith('ok')\n"
        "        # TEST-PLAN.md claim rule: the four A/B gates above and a passing window check\n"
        "        if cpu_lower and wc['verdict'] == 'PASS':\n"
        "            out.append('- SPEED-UP SHOWN: in the real GUI session on this machine, the patched driver used less qube '\n"
        "                       'Xorg CPU for the terminal load (%+.0f%%), with the same work and no transient grants seen.'\n"
        "                       % headline['xorg_cpu_change'])\n"
        "        elif cpu_lower:\n"
        "            out.append('- SPEED-UP NOT CLAIMED: the patched driver used less qube Xorg CPU for the terminal load '\n"
        "                       '(%+.0f%%), with the same work and no transient grants seen, but the claim rule also needs a '\n"
        "                       'passing window check and the window check is %s.' % (headline['xorg_cpu_change'], wc['verdict']))\n"
        "        elif churn_only:\n",
    ),
    (
        "    wc = wincheck(base)\n"
        "    out += ['', '## Functional check of window kinds (real session, dom0 pixels)', '', '- Verdict: **%s**' % wc['verdict']]\n",
        "    out += ['', '## Functional check of window kinds (real session, dom0 pixels)', '', '- Verdict: **%s**' % wc['verdict']]\n",
    ),
]

text = open(PATH).read()
before = hashlib.sha256(text.encode()).hexdigest()
for old, new in EDITS:
    if text.count(old) != 1:
        sys.exit("ABORT: expected 1 match, found %d for: %r" % (text.count(old), old[:80]))
for old, new in EDITS:
    text = text.replace(old, new)
open(PATH, "w").write(text)
print("EDITED analyze.py sha256 %s -> %s" % (before, hashlib.sha256(text.encode()).hexdigest()))
