#!/bin/bash
# perf2b2-ac qvmtemplate live check, download (request commands 9-11), run as the normal user.
echo "== DL start $(date -u +%FT%TZ) as $(id -un)"
qvm-template download --downloaddir /var/tmp/qvmt-dl debian-13-minimal; echo "download exit $?"
sha256sum /var/tmp/qvmt-dl/*.rpm
ls -la /var/tmp/qvmt-dl
echo "== DL end $(date -u +%FT%TZ)"
