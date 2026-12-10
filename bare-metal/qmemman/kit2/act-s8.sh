# Scenario 8: a throwaway qube (perf2bm-qm-i7) stops its meminfo-writer and writes a rising number
# to memory/meminfo 10 times a second for 60 s (each value 301 MiB above the previous), on the idle desktop.
. /root/perf2bm-qm/bin/lib.sh
sleep 30
mark writer_begin
QT=120 qrun perf2bm-qm-i7 'systemctl stop qubes-meminfo-writer; python3 /home/user/perf2bm/risingwriter.py 60; systemctl start qubes-meminfo-writer; systemctl is-active qubes-meminfo-writer'
mark writer_end
sleep 30
mark obs_end
