set -u
M=/home/user/QubesIncoming
while grep -q " $M/" /proc/mounts; do umount -l "$(grep " $M/" /proc/mounts | awk '{print $2}' | head -1)"; done
mountpoint -q $M && umount -l $M
mount -t tmpfs -o size=1200m,mode=0700,uid=1000,gid=1000,fscontext=system_u:object_r:fs_t:s0,rootcontext=system_u:object_r:qubes_unpacked_file_t:s0 tmpfs $M && echo mounted
ls -laZd $M; grep QubesIncoming /proc/mounts | cut -c1-200
python3 /tmp/pipe.py sys:- 16 1 2>&1 | tail -3
grep -c pbtest /proc/mounts
