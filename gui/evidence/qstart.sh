# dom0: start a command in pb-gui-1 in the background (nohup) with retries. usage: bash qstart.sh USER 'cmd'
U=$1; shift
for i in 1 2 3 4 5 6; do
  if timeout 100 qvm-run -p --no-gui -u $U pb-gui-1 "nohup sh -c '$*' >/dev/null 2>&1 & echo started" 2>/dev/null; then exit 0; fi
  sleep 3
done
echo FAILED; exit 1
