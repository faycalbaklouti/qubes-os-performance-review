#!/bin/bash
B=./build
cd "$B" || exit 1
echo "start $(date -u +%Y-%m-%dT%H:%M:%SZ)"
if bash ./rebuild.sh "$B/rebuild-check-1"; then
    echo "end $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo JOB-DONE
else
    echo "JOB-FAILED rc=$?"
fi
