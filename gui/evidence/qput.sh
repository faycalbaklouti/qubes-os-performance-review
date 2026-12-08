# dom0: copy stdin to a file in pb-gui-1 with retries.  usage: bash qput.sh DEST USER < file
DEST=$1; U=${2:-user}; tmp=$(mktemp); cat > $tmp
for i in 1 2 3 4 5 6; do
  if timeout 100 qvm-run -p --no-gui -u $U pb-gui-1 "cat > $DEST && echo stored $DEST" < $tmp 2>/dev/null; then rm -f $tmp; exit 0; fi
  sleep 3
done
rm -f $tmp; echo FAILED $DEST; exit 1
