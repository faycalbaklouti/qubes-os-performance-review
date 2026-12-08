# Real-hardware check (this Qubes disposable): does one 1-byte mmap write dirty a whole large folio on ext4?
import os,mmap,time
P=os.path.expanduser("~/vnf-folio-test.bin"); SZ=16<<20; STEP=128<<10
def wb(): return int([l for l in open("/proc/self/io") if l.startswith("write_bytes")][0].split()[1])
fd=os.open(P,os.O_RDWR|os.O_CREAT|os.O_TRUNC,0o600)
os.write(fd,b"\0"*SZ); os.fsync(fd)
def drop(): os.fsync(fd); os.posix_fadvise(fd,0,0,os.POSIX_FADV_DONTNEED)
def touch(m):
    a=wb()
    for off in range(0,SZ,STEP): m[off]=(m[off]+1)%256
    b=wb(); m.flush(); return (b-a)/1024
try:
    print("kernel",os.uname().release,"fs",os.popen("findmnt -no FSTYPE -T "+P).read().strip(),"read_ahead_kb",open("/sys/block/xvdb/queue/read_ahead_kb").read().strip())
    drop(); os.lseek(fd,0,0)
    while os.read(fd,1<<20): pass                      # sequential read -> readahead populates the page cache
    m=mmap.mmap(fd,SZ); k=touch(m); m.close()
    print(f"A page cache filled by sequential read (readahead): {SZ//STEP} one-byte mmap writes -> {k:.0f} KiB accounted as written = {k/(SZ//STEP):.1f} KiB per touched page")
    drop()
    m=mmap.mmap(fd,SZ); m.madvise(mmap.MADV_RANDOM); k=touch(m); m.close()
    print(f"B page cache filled by single-page faults (MADV_RANDOM):   {SZ//STEP} one-byte mmap writes -> {k:.0f} KiB accounted as written = {k/(SZ//STEP):.1f} KiB per touched page")
finally:
    os.close(fd); os.unlink(P)
