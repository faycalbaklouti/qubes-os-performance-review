import socket,sys,time,struct
m=sys.argv[1]
if m=="recv":
    port=int(sys.argv[2]); out=sys.argv[3]
    s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("0.0.0.0",port)); s.listen(1)
    c,a=s.accept(); c.settimeout(0.2); n=0; t=time.time()
    open(out+".peer","w").write("%s %d\n"%a)
    while True:
        try:
            d=c.recv(65536)
            if not d: break
            n+=len(d)
        except socket.timeout: pass
        except OSError: break
        if time.time()-t>=0.1:
            open(out,"w").write(str(n)); t=time.time()
elif m=="send":
    host=sys.argv[2]; port=int(sys.argv[3]); lport=int(sys.argv[4])
    s=socket.socket(); s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind(("0.0.0.0",lport)); s.connect((host,port)); s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    b=b"x"*1000
    while True:
        s.send(b); time.sleep(0.002)
elif m=="inject":
    # forged TCP segment with an absurd sequence number: src=sip:sport -> dip:dport
    sip,sport,dip,dport=sys.argv[2],int(sys.argv[3]),sys.argv[4],int(sys.argv[5])
    def ck(b):
        if len(b)%2: b+=b"\0"
        x=sum(struct.unpack("!%dH"%(len(b)//2),b))
        while x>>16: x=(x&0xffff)+(x>>16)
        return (~x)&0xffff
    pay=b"INJECTED"
    r=socket.socket(socket.AF_INET,socket.SOCK_RAW,socket.IPPROTO_TCP); r.bind((sip,0))
    n=0
    for k in range(8):
        for ack in (0x10000000,0x90000000):
            sq=(k*0x20000000+0x1234)&0xffffffff
            tcp=struct.pack("!HHIIBBHHH",sport,dport,sq,ack,5<<4,0x18,1000,0,0)
            ps=socket.inet_aton(sip)+socket.inet_aton(dip)+struct.pack("!BBH",0,6,len(tcp)+len(pay))
            c=ck(ps+tcp+pay); t2=tcp[:16]+struct.pack("!H",c)+tcp[18:]
            for i in range(3): r.sendto(t2+pay,(dip,0)); n+=1; time.sleep(0.01)
    print(n)
