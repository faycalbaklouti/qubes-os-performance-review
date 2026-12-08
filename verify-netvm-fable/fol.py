import os,struct,subprocess,collections,time
J=int(subprocess.check_output(["pidof","systemd-journald"]).split()[0])
def snap():
    pm=open(f"/proc/{J}/pagemap","rb"); kf=open("/proc/kpageflags","rb")
    fol={}  # head pfn -> [npages_mapped, dirty]
    files=collections.Counter()
    for l in open(f"/proc/{J}/maps"):
        if "/var/log/journal" not in l: continue
        a,b=[int(x,16) for x in l.split()[0].split("-")]
        files[l.split()[-1][-40:]]+=(b-a)//4096
        pm.seek(a//4096*8); buf=pm.read((b-a)//4096*8)
        for i in range(0,len(buf),8):
            e=struct.unpack("<Q",buf[i:i+8])[0]
            if not e>>63&1: continue
            pfn=e&((1<<55)-1)
            kf.seek(pfn*8); fl=struct.unpack("<Q",kf.read(8))[0]
            head=pfn
            if fl&(1<<16):  # tail: walk back to head
                h=pfn
                while h>0:
                    h-=1; kf.seek(h*8); f2=struct.unpack("<Q",kf.read(8))[0]
                    if f2&(1<<15): break
                head=h
            if head not in fol:
                # folio size: count tails after head
                n=1
                if fl&((1<<15)|(1<<16)):
                    q=head+1
                    while True:
                        kf.seek(q*8); f3=struct.unpack("<Q",kf.read(8))[0]
                        if f3&(1<<16) and not f3&(1<<15): n+=1; q+=1
                        else: break
                kf.seek(head*8); fh=struct.unpack("<Q",kf.read(8))[0]
                fol[head]=[n,bool(fh&(1<<4)) or bool(fl&(1<<4)),bool(fh&(1<<8))]
    return fol,files
fol,files=snap()
hist=collections.Counter(); dh=collections.Counter()
for h,(n,d,w) in fol.items():
    hist[n]+=1
    if d or w: dh[n]+=1
print("kernel",os.uname().release,"| mapped journal files:",len(files))
print("folio size (4k pages): count of folios mapped by journald")
for n in sorted(hist): print(f"  {n:4d} pages ({n*4:5d} KiB): {hist[n]:6d} folios, {dh[n]:5d} dirty/under writeback now")
tp=sum(n*c for n,c in hist.items()); dp=sum(n*c for n,c in dh.items()); df=sum(dh.values())
print(f"total folios {sum(hist.values())} = {tp} pages; dirty now: {df} folios = {dp} pages = {dp*4} KiB; avg dirty folio = {dp*4/max(df,1):.1f} KiB")
