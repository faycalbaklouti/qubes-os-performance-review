#!/bin/bash
# perf2b2-ac package freshness check (check only, nothing installed), as root.
echo "== FRESH start $(date -u +%FT%TZ)"
timeout 900 qubes-dom0-update --check-only; echo "check-only rc=$?"
timeout 900 qubes-dom0-update --check-only --enablerepo=qubes-dom0-security-testing; echo "check-only security-testing rc=$?"
echo "== FRESH end $(date -u +%FT%TZ)"
