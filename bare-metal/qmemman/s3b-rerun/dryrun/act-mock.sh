#!/bin/bash
# perf2bm scenario 3b rerun, dry run on AWS without the host: runs kit/act_s3br.py (timings shortened) and
# kit/swapreset.sh (with a fake /proc/swaps and /proc/meminfo) against fake xen bindings, a fake `xl` and a fake
# `qvm-run`, then checks the marks with ana/s3rban.py's start-state rule. Usage: act-mock.sh
set -u
RR=./s3b-rerun
SB=$RR/dryrun/act-mock
rm -rf "$SB"; mkdir -p "$SB/fakebin" "$SB/pylib/xen/lowlevel"
: > "$SB/pylib/xen/__init__.py"; : > "$SB/pylib/xen/lowlevel/__init__.py"
cat > "$SB/pylib/xen/lowlevel/xs.py" <<'EOF'
STORE = {"/local/domain/5/memory/meminfo": "834000", "/local/domain/5/memory/target": "1519616",
         "/local/domain/5/memory/hotplug-max": "1536000"}


class xs:
    def read(self, _t, path):
        v = STORE.get(path)
        return v.encode() if v is not None else None

    def write(self, _t, path, value):
        STORE[path] = value
EOF
cat > "$SB/pylib/xen/lowlevel/xc.py" <<'EOF'
class xc:
    def domain_getinfo(self):
        return [{"domid": 0, "mem_kb": 4177920}, {"domid": 5, "mem_kb": 1519616}]
EOF
printf '#!/bin/bash\necho 5\n' > "$SB/fakebin/xl"
printf 'Filename\tType\tSize\tUsed\tPriority\n/dev/zram0 partition\t348156\t70656\t100\n/dev/xvdc1 partition\t1048572\t0\t-2\n' > "$SB/swaps"
printf 'MemTotal:        1459000 kB\nSwapTotal:       1396728 kB\nSwapFree:        1326072 kB\n' > "$SB/meminfo"
sed -e "s#/proc/swaps#$SB/swaps#g" -e "s#/proc/meminfo#$SB/meminfo#g" "$RR/kit/swapreset.sh" > "$SB/swapreset-fake.sh"
cat > "$SB/fakebin/swapoff" <<EOF
#!/bin/bash
echo "swapoff \$*" >> "$SB/swapcalls.log"
sed -i 's/^SwapFree:.*/SwapFree:        1396728 kB/' "$SB/meminfo"
EOF
cat > "$SB/fakebin/swapon" <<EOF
#!/bin/bash
echo "swapon \$*" >> "$SB/swapcalls.log"
EOF
cat > "$SB/fakebin/qvm-run" <<EOF
#!/bin/bash
cmd="\${*: -1}"
case "\$cmd" in
*swapreset.sh*) bash "$SB/swapreset-fake.sh" ;;
*grow3gw.py*)
  echo "ready memtotal_kB=1459000 memavail_kB=690000 swaptotal_kB=1396728 swapfree_kB=1396728"
  read -r _go
  echo "started mono=123.456789"
  sleep 0.2
  echo "alloc_3GiB_s=3.000 memavail_before_kB=690000 memavail_after_kB=500000 memtotal_before_kB=1459000 memtotal_ramp_end_kB=4500000 memtotal_hold_end_kB=4600000 pswpin=0 pswpout=0 oom_kill=0"
  echo "py_rc=0"; echo "dmesg_oom_lines=0" ;;
*) echo "unexpected command: \$cmd" >&2; exit 9 ;;
esac
EOF
chmod 755 "$SB"/fakebin/*
sed -e 's/^QUIET_S = 15$/QUIET_S = 0.5/' -e 's/^GUEST_WAIT_S = 3$/GUEST_WAIT_S = 0.2/' -e 's/^AFTER_S = 12$/AFTER_S = 0.3/' \
    -e 's/^FIRST_SLEEP_S = 10$/FIRST_SLEEP_S = 0.1/' -e "s/^GATE_MAX_WAIT_S = 90$/GATE_MAX_WAIT_S = 2/" "$RR/kit/act_s3br.py" > "$SB/act_s3br_test.py"
diff "$RR/kit/act_s3br.py" "$SB/act_s3br_test.py" | grep -c '^>' | sed 's/^/timing lines changed: /'
cd "$SB" || exit 1
PATH=$SB/fakebin:$PATH PYTHONPATH=$SB/pylib python3 -B act_s3br_test.py 2 start > marks-start.txt 2> err-start.txt; echo "act start rc=$?"
PATH=$SB/fakebin:$PATH PYTHONPATH=$SB/pylib timeout 60 python3 -B act_s3br_test.py 1 short > marks-short.txt 2> err-short.txt; echo "act short rc=$?"
cat err-start.txt err-short.txt
cut -d' ' -f2 marks-start.txt | tr '\n' ' '; echo
grep -E "MARK (swapreset_1|guest_ready_1|start_state_1|raise_1|grow_end_1) " marks-start.txt
grep -E "MARK (raise_1|start_state_1) " marks-short.txt
echo "swap calls: $(tr '\n' ';' < swapcalls.log)"
PYTHONPATH=$RR/ana python3 -B - <<EOF
import re, sys
sys.argv = ["s3rban.py"]
import s3rban
marks = {m[1]: (float(m[2]), float(m[3]), m[4]) for m in map(s3rban.MRE.match, open("$SB/marks-start.txt").read().splitlines()) if m}
for i in (1, 2):
    print("repeat", i, s3rban.start_state(marks, i, None))
EOF
