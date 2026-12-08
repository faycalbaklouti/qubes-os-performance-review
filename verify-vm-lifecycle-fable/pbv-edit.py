# Applied inside throwaway template clone pb-verify-t only. Makes patches 0001/0004 selectable
# per boot through kernel command line tokens so one AppVM can be booted pre/post.
import re
p='/usr/lib/qubes/init/mount-dirs.sh'
s=open(p).read()
old='under_systemd && systemctl daemon-reload || exit 0\n'
assert s.endswith(old)
s=s[:-len(old)]+'''if grep -qw pbv_noreload /proc/cmdline; then
  # patch 0001: no daemon-reload
  exit 0
fi
'''+old
open(p,'w').write(s)

p='/usr/bin/qubes-session'
s=open(p).read()
old='/usr/bin/qubes-session-autostart QUBES X-QUBES "X-$VMTYPE" "X-$UPDTYPE"\n'
assert s.count(old)==1
new='''if grep -qw pbv_fork /proc/cmdline; then
    # patch 0004 as written
    /usr/bin/qrexec-fork-server &
    PBV_ENVS=X-PBVFORK
elif grep -qw pbv_forkfix /proc/cmdline; then
    # patch 0004 with default SIGINT/SIGQUIT restored
    ( trap - INT QUIT; exec /usr/bin/qrexec-fork-server ) &
    PBV_ENVS=X-PBVFORK
fi
/usr/bin/qubes-session-autostart QUBES X-QUBES "X-$VMTYPE" "X-$UPDTYPE" $PBV_ENVS
'''
s=s.replace(old,new)
open(p,'w').write(s)

p='/etc/xdg/autostart/qubes-qrexec-fork-server.desktop'
s=open(p).read()
assert 'NotShowIn' not in s
if not s.endswith('\n'): s+='\n'
s+='NotShowIn=X-PBVFORK;\n'
open(p,'w').write(s)
print('edited')
