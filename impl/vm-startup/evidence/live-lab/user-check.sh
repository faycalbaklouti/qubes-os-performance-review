# Run as the default user through qrexec (GUI path, i.e. via the fork server)
p=$$ chain=
while [ "$p" -gt 1 ]; do
    chain="$chain $(cat /proc/$p/comm)[$p]"
    p=$(awk '/^PPid/{print $2}' /proc/$p/status)
done
echo "ancestors:$chain"
grep -E '^SigIgn' /proc/self/status
python3 -c 'import signal; print("python SIGINT handler:", signal.getsignal(signal.SIGINT))'
