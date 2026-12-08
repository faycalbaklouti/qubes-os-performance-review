#!/bin/bash
# Regenerate all gui implementation evidence logs (see notes/impl-gui.md).
cd "$(dirname "$0")"
./run-agent-test.sh > evidence/agent-pixmap-test.log 2>&1
./build-driver.sh origin/main perf/gui > evidence/agent-driver-build.log 2>&1
(source ./run-daemon-vchan-test.sh
 run main-prefix origin/main test-only
 run main-prefix-ubsan-recover origin/main test-only SANITIZE="-fsanitize=address,undefined"
 run prototype proto/vchan test-only
 run prototype-xen-model-ubsan-recover proto/vchan test-only test_backends=xen SANITIZE="-fsanitize=address,undefined"
 run main-postfix-commit-only perf/gui~1 ""
 run main-postfix perf/gui ""
) > evidence/daemon-vchan-test-main.log 2>&1
(source ./run-daemon-vchan-test.sh
 run r43-prefix-ubsan-recover origin/release4.3 test-only SANITIZE="-fsanitize=address,undefined"
 run r43-postfix perf/gui-release4.3 ""
) > evidence/daemon-vchan-test-release4.3.log 2>&1
(source ./run-daemon-tray-test.sh
 run main-prefix origin/main test-only
 run prototype proto/tray test-only
 run main-postfix perf/gui
) > evidence/daemon-tray-test-main.log 2>&1
(source ./run-daemon-tray-test.sh
 run r43-prefix origin/release4.3 test-only
 run r43-postfix perf/gui-release4.3
) > evidence/daemon-tray-test-release4.3.log 2>&1
./build-daemon-objs.sh origin/main proto/vchan perf/gui perf/gui-release4.3 > evidence/daemon-objs-build.log 2>&1
