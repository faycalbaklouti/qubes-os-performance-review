#!/bin/bash
# Usage: [RUN_ID=...] 20-measure.sh [root@dom0-host]
# Interleaved A/B runs: for each scenario, ROUNDS rounds of (A, B) or, with
# ORDER=ABBA, (A, B) / (B, A) alternating. Rerunning with the same RUN_ID
# resumes and skips runs that already have a record.
set -euo pipefail
. "$(dirname "$0")/lib.sh"
p2f_load_config "${1:-}"
RUN_ID=${RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}
local_dir=$RESULTS_DIR/$RUN_ID
mkdir -p "$local_dir"
jsonl=$local_dir/runs.jsonl
touch "$jsonl"
rres=$P2F_RD/results/$RUN_ID
echo "run id $RUN_ID, results in $local_dir"

d0 "mkdir -p $rres && setsid -f python3 $P2F_RD/dom0/p2f-qwait.py events --out $rres/events.jsonl --pidfile $rres/events.pid < /dev/null > $rres/events.log 2>&1"
stop_events() {
    d0 "kill \$(cat $rres/events.pid 2>/dev/null) 2>/dev/null || true" || true
}
trap stop_events EXIT

fails=0
for scenario in $SCENARIOS; do
    for ((r = 1; r <= ROUNDS; r++)); do
        arms=(a b)
        if [[ $ORDER == ABBA ]] && ((r % 2 == 0)); then
            arms=(b a)
        fi
        for arm in "${arms[@]}"; do
            if p2f_have_run "$jsonl" "$scenario" "$arm" "$r"; then
                continue
            fi
            echo "$(date -u +%T) $scenario round $r/$ROUNDS arm $arm"
            if line=$(d0 "bash $P2F_RD/dom0/p2f-round.sh $scenario $arm $r $RUN_ID"); then
                printf '%s\n' "$line" | tail -n 1 >> "$jsonl"
                fails=0
            else
                echo "run failed: $scenario $arm round $r" >&2
                fails=$((fails + 1))
                if ((fails >= 3)); then
                    p2f_die "3 failed runs in a row; fix the cause, then rerun with RUN_ID=$RUN_ID to resume"
                fi
            fi
        done
    done
done
echo "measurement done: $jsonl"
