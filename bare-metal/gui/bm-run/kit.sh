#!/bin/bash
# Runs kit/bm-gui.sh against the bare-metal dom0 through the lane's ssh wrapper (bin/ssh).
# Results go to ../results/root_perf2bm-dom0/ (the kit's default for -d root@perf2bm-dom0).
L=./bm-run
PATH=$L/bin:$PATH exec ./kit/bm-gui.sh -d root@perf2bm-dom0 "$@"
