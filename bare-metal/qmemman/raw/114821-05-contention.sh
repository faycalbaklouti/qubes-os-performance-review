cat > /root/perf2bm-qm/bin/contention.py <<'EOF'

import xen.lowlevel.xs, xen.lowlevel.xc
xs = xen.lowlevel.xs.xs(); xc = xen.lowlevel.xc.xc()
def r(i, k):
    v = xs.read('', '/local/domain/%d/%s' % (i, k)); return v.decode() if v else '-'
tot_t = 0
for d in xc.domain_getinfo():
    i = d['domid']; t = r(i, 'memory/target'); sm = r(i, 'memory/static-max'); mi = r(i, 'memory/meminfo')
    print("%3d %-15s act=%6d MiB target=%6s MiB static-max=%6s MiB used(meminfo)=%6s MiB" % (i, r(i,'name'), d['mem_kb']//1024,
          int(t)//1024 if t != '-' else '-', int(sm)//1024 if sm != '-' else '-', int(mi)//1024 if mi.isdigit() else mi))
print("xen free MiB", xc.physinfo()['free_memory']//1024, "total MiB", xc.physinfo()['total_memory']//1024)
print("avail file", open('/var/run/qubes/qmemman-avail-mem').read())

EOF
python3 /root/perf2bm-qm/bin/contention.py; uptime; systemctl is-active qubes-qmemman
