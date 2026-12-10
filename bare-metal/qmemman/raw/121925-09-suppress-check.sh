
journalctl -b -o short-iso --no-pager | grep -i 'suppressed' | sed 's/^\(.\{220\}\).*/\1/'
echo "== get_feat_preload"
grep -n 'def get_feat_preload\b' -A 12 /usr/lib/python3.13/site-packages/qubes/vm/mix/dvmtemplate.py | head -20
