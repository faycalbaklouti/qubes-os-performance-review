D=/tmp/perf2b2-ac; S=w2; command rm -f $D/$S.done $D/$S.log
setsid -f runuser -l user -c "bash $D/$S.sh > $D/$S.log 2>&1; echo STEPRC=\$? > $D/$S.done" < /dev/null > /dev/null 2>&1
sleep 1; pgrep -af "$S.sh" | head -3; date -u +%FT%T.%3NZ; echo LAUNCHED $S
