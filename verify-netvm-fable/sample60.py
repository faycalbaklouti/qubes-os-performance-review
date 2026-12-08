import os,time,struct,subprocess,re
J=int(subprocess.check_output(["pidof","systemd-journald"]).split()[0])
def io():
    d={}
    for l in open(f"/proc/{J}/io"): k,v=l.split(":"); d[k]=int(v)
    return d
def disk():
    d={}
    for l in open("/proc/diskstats"):
        f=l.split()
        if f[2] in("xvda","xvda3","xvdb","xvdc"): d[f[2]]=(int(f[7]),int(f[9]))
    return d
def vm():
    d={}
    for l in open("/proc/vmstat"):
        k,v=l.split()
        if k in("nr_dirtied","nr_written","pgpgout"): d[k]=int(v)
    return d
print("kernel",os.uname().release)
for p in ("/sys/kernel/mm/transparent_hugepage/enabled","/sys/kernel/mm/transparent_hugepage/shmem_enabled"):
    try: print(p.split('/')[-1],open(p).read().strip())
    except Exception as e: print(e)
# folio analysis for journal mappings
try:
    pm=open(f"/proc/{J}/pagemap","rb"); kf=open("/proc/kpageflags","rb")
    tot=comp=0; maps=0
    for l in open(f"/proc/{J}/maps"):
        if ".journal" not in l or "/var/log/journal" not in l: continue
        maps+=1
        a,b=[int(x,16) for x in l.split()[0].split("-")]
        pm.seek(a//4096*8); buf=pm.read((b-a)//4096*8)
        for i in range(0,len(buf),8):
            e=struct.unpack("<Q",buf[i:i+8])[0]
            if e>>63&1:
                pfn=e&((1<<55)-1); tot+=1
                kf.seek(pfn*8); fl=struct.unpack("<Q",kf.read(8))[0]
                if fl&(1<<15|1<<16): comp+=1
    print("journal mappings",maps,"present pages",tot,"in compound(large) folios",comp)
except Exception as e: print("pagemap err",e)
a=(io(),disk(),vm(),time.time())
time.sleep(60)
b=(io(),disk(),vm(),time.time()); dt=b[3]-a[3]
n=int(subprocess.check_output("journalctl --since=-60s -o cat --no-pager -q | wc -l",shell=True))
wb=(b[0]["write_bytes"]-a[0]["write_bytes"])/1024
print(f"dt={dt:.1f}s journald write_bytes KiB/s={wb/dt:.1f} wchar KiB/s={(b[0]['wchar']-a[0]['wchar'])/1024/dt:.2f} syscw/s={(b[0]['syscw']-a[0]['syscw'])/dt:.1f}")
for k in b[1]:
    print(k,"writes/s=%.2f KiB/s=%.1f"%((b[1][k][0]-a[1][k][0])/dt,(b[1][k][1]-a[1][k][1])/2/dt))
print({k:(b[2][k]-a[2][k]) for k in b[2]}, "journal lines(60s)~",n, "KiB per line=%.1f"%(wb/max(n,1)))
