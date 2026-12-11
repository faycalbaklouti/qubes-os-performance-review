#!/bin/bash
# perf2bm scenario 3b rerun (AWS): write kit/SHA256SUMS for the files in kit/ (push-kit.sh checks it in dom0).
# Unlike the first run's mk-kit.sh it copies nothing, so it cannot undo edits in kit/.
set -eu
cd ./s3b-rerun/kit
chmod 755 ./*.sh act_s3br.py
find . -maxdepth 1 -type f ! -name SHA256SUMS -printf '%f\n' | sort | xargs sha256sum > SHA256SUMS
cat SHA256SUMS
