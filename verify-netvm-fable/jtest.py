import os,time,struct,subprocess,sys,collections
J=int(subprocess.check_output(["pidof","systemd-journald"]).split()[0])
def io():
    return {l.split(":")[0]:int(l.split(":")[1]) for l in open(f"/proc/{J}/io")}
def disk():
    for l in open("/proc/diskstats"):
        f=l.split()
        if f[2]=="xvda": return int(f[9])/2   # KiB written
def vm():
    return {l.split()[0]:int(l.split()[1]) for l in open("/proc/vmstat") if l.split()[0] in("nr_dirtied","nr_written")}
def folios():
    pm=open(f"/proc/{J}/pagemap","rb"); kf=open("/proc/kpageflags","rb")
    tot=0; sizes=collections.Counter(); cur=0; dirty=0
    for l in open(f"/proc/{J}/maps"):
        if "/var/log/journal" not in l: continue
        a,b=[int(x,16) for x in l.split()[0].split("-")]
        pm.seek(a//4096*8); buf=pm.read((b-a)//4096*8)
        for i in range(0,len(buf),8):
            e=struct.unpack("<Q",buf[i:i+8])[0]
            if not e>>63&1: continue
            pfn=e&((1<<55)-1); tot+=1
            kf.seek(pfn*8); fl=struct.unpack("<Q",kf.read(8))[0]
            if fl&(1<<4): dirty+=1
            if fl&(1<<15): sizes["large"]+=1          # compound head
            elif fl&(1<<16): sizes["tail"]+=1
            else: sizes["4k"]+=1
    return tot,sizes,dirty
def nlines(since):
    return int(subprocess.check_output(f"journalctl --since=@{int(since)} -o cat --no-pager -q | wc -l",shell=True))
print("kernel",os.uname().release,"journald pid",J)
t,s,d=folios(); print(f"journal pages mapped by journald: {t}; in large folios: {s['large']+s['tail']} (mapped head pages {s['large']}); 4k folios: {s['4k']}")
def phase(name,secs,fn):
    a=(io(),disk(),vm(),time.time()); fn(); b=(io(),time.time(),vm())
    n=nlines(a[3]); wb=(b[0]["write_bytes"]-a[0]["write_bytes"])/1024
    time.sleep(45)   # let writeback (dirty_expire 30 s + 5 s) reach the disk
    c=(disk(),vm(),io())
    wb2=(c[2]["write_bytes"]-a[0]["write_bytes"])/1024
    print(f"{name}: {b[1]-a[3]:.0f}s journal lines={n} | journald write_bytes +{wb:.0f} KiB during, +{wb2:.0f} KiB incl. 45 s settle = {wb2/max(n,1):.1f} KiB/line | xvda written +{c[0]-a[1]:.0f} KiB (all processes) | nr_dirtied +{c[1]['nr_dirtied']-a[2]['nr_dirtied']} pages")
phase("idle baseline",30,lambda: time.sleep(30))
def one_proc():
    p=subprocess.Popen(["systemd-cat","-t","vnf-jtest-a"],stdin=subprocess.PIPE)
    for i in range(600):
        p.stdin.write(f"vnf journald amplification test line {i} one long-lived process\n".encode()); p.stdin.flush(); time.sleep(0.1)
    p.stdin.close(); p.wait()
def many_proc():
    for i in range(600):
        subprocess.run(["logger","-t","vnf-jtest-b",f"vnf journald amplification test line {i} new process each line"]); time.sleep(0.097)
phase("A 600 lines @10/s, one process",60,one_proc)
phase("B 600 lines @10/s, new process per line",60,many_proc)
t,s,d=folios(); print(f"after: journal pages mapped: {t}; in large folios: {s['large']+s['tail']}; 4k: {s['4k']}")
