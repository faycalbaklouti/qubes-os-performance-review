#!/bin/bash
# Functional checks of the Qubes netvm ruleset + flowtable in private network namespaces (AWS host,
# non-nested Linux, NOT a Qubes system). Only vnf-* namespaces are touched; removed at exit.
set -u
SRC=$1; D=$(cd "$(dirname "$0")"; pwd)
NET=$SRC/qubes-core-agent-linux/network
CLI=10.137.99.2; GW=10.137.99.1; DST=203.0.113.9; PORT=5301; LPORT=40111
R="ip netns exec vnf-rtr"; C="ip netns exec vnf-cli"; S="ip netns exec vnf-srv"
killp() { pkill -f "$D/vnf-tcp.py" 2>/dev/null; }
cleanup() { killp; for n in vnf-cli vnf-cli2 vnf-rtr vnf-srv; do ip netns del $n 2>/dev/null; done; rm -f $D/rx.cnt $D/rx.cnt.peer; }
trap cleanup EXIT
load_qubes_ruleset() {
  $R nft -f $NET/qubes-ipv4.nft || exit 1
  $R nft -f $NET/qubes-antispoof.nft || exit 1
  $R nft -f - <<EOT || exit 1
table ip qubes-firewall {
  set dns-addr {
    type ipv4_addr
  }
  chain qubes-forward {
  }
  chain forward {
    type filter hook forward priority 0;
    policy drop;
    ct state established,related accept
    meta iifname != "vif*" accept
    jump qubes-forward
  }
  chain prerouting {
    type filter hook prerouting priority -300;
    policy accept;
  }
  chain postrouting {
    type filter hook postrouting priority -300;
    policy accept;
  }
}
table ip qubes-firewall {
  chain qbs-10-137-99-2 {
    accept
  }
  chain qubes-forward {
    ip saddr $CLI jump qbs-10-137-99-2
  }
  chain prerouting {
    iifname != "vif*" ip saddr { $CLI } drop
  }
  chain postrouting {
    oifname != "vif*" ip daddr { $CLI } drop
  }
}
EOT
  $R nft "add element ip qubes allowed { \"vif99.0\" . $CLI }
add element ip qubes downstream { $CLI }" || exit 1
}
load_flowtable() {  # verbatim logic from network/vif-route-qubes (online)
  interfaces=$($R sh -c 'sep=""; for i in /proc/sys/net/ipv4/conf/*; do i=${i##*/}; case $i in (all|default|*[!A-Za-z0-9._]*) continue;; esac; printf "%s%s" "$sep" "$i"; sep=", "; done')
  $R nft "
add table inet qubes-nat-accel
delete table inet qubes-nat-accel
table inet qubes-nat-accel {
   flowtable qubes-accel {
      hook ingress priority filter
      devices = { $interfaces }
   }
   chain qubes-accel {
      type filter hook forward priority filter + 5; policy accept;
      meta l4proto { tcp, udp } iifgroup 2 oifgroup 1 flow add @qubes-accel
      counter
   }
}" || exit 1
  echo "   flowtable devices: $interfaces"
}
add_uplink() { # $1 group
  ip link add upl0 netns vnf-rtr type veth peer name s0 netns vnf-srv
  $R ip addr add 192.168.77.1/24 dev upl0; $R ip link set dev upl0 group $1 up
  $S ip addr add 192.168.77.2/24 dev s0; $S ip link set s0 up
  $S ip route replace default via 192.168.77.1
  $R ip route replace $DST via 192.168.77.2 dev upl0
}
setup() { # $1 uplink group, $2 = fresh|stale (stale: flowtable created before the uplink exists)
  cleanup
  ip netns add vnf-cli; ip netns add vnf-rtr; ip netns add vnf-srv
  ip link add c0 netns vnf-cli type veth peer name vif99.0 netns vnf-rtr
  $R sysctl -qw net.ipv4.ip_forward=1
  $R sh -c "echo 1 > /proc/sys/net/ipv4/conf/vif99.0/proxy_arp"
  $R ip link set lo up; $R ip addr add $GW/32 dev vif99.0; $R ip link set dev vif99.0 group 2 up
  $R ip route add $CLI dev vif99.0
  $C ip link set lo up; $C ip addr add $CLI/32 dev c0; $C ip link set c0 up
  $C ip route add $GW dev c0; $C ip route add default via $GW dev c0
  $S ip link set lo up; $S ip addr add $DST/32 dev lo
  $S sysctl -qw net.ipv4.conf.all.rp_filter=0 net.ipv4.conf.default.rp_filter=0
  # second path (stands for a VPN tunnel / other uplink), group 0
  ip link add alt0 netns vnf-rtr type veth peer name s1 netns vnf-srv
  $R ip addr add 192.168.78.1/24 dev alt0; $R ip link set alt0 up
  $S ip addr add 192.168.78.2/24 dev s1; $S ip link set s1 up
  load_qubes_ruleset
  [ "$2" = stale ] && load_flowtable
  add_uplink $1
  [ "$2" = fresh ] && load_flowtable
  $S python3 $D/vnf-tcp.py recv $PORT $D/rx.cnt & sleep 0.4
  $C python3 $D/vnf-tcp.py send $DST $PORT $LPORT & sleep 2
}
rate() { a=$(cat $D/rx.cnt); sleep 2; b=$(cat $D/rx.cnt); echo "$(( (b-a)/2000 )) kB/s"; }
txp() { $R cat /sys/class/net/$1/statistics/tx_packets; }
ctflags() { $R conntrack -L -p tcp --dport $PORT 2>/dev/null | grep -o '\[[A-Z_]*\]' | sort -u | tr '\n' ' '; }
accel() { $R nft list chain inet qubes-nat-accel qubes-accel 2>/dev/null | grep -o 'counter packets [0-9]*' | tail -1; }
hdr() { echo; echo "=== $*"; }


for g in 1 0; do
  hdr "T7 uplink group $g: a second qube (vif98.0) forges segments with the first qube's address and the exact 5-tuple of its running connection"
  setup $g fresh
  C2="ip netns exec vnf-cli2"
  ip netns add vnf-cli2
  ip link add c1 netns vnf-cli2 type veth peer name vif98.0 netns vnf-rtr
  $R sh -c "echo 1 > /proc/sys/net/ipv4/conf/vif98.0/proxy_arp"
  $R ip addr add $GW/32 dev vif98.0; $R ip link set dev vif98.0 group 2 up; $R ip route add 10.137.98.2 dev vif98.0
  $R nft "add element ip qubes allowed { \"vif98.0\" . 10.137.98.2 }
add element ip qubes downstream { 10.137.98.2 }"
  load_flowtable     # vif-route-qubes rebuilds the table on every vif online
  $C2 ip link set lo up; $C2 ip addr add 10.137.98.2/32 dev c1; $C2 ip link set c1 up
  $C2 ip addr add $CLI/32 dev lo
  $C2 ip route add $GW dev c1; $C2 ip route add default via $GW dev c1
  $C2 sysctl -qw net.ipv4.conf.all.rp_filter=0
  $S nft "add table ip t; add chain ip t in { type filter hook input priority 0; }; add rule ip t in tcp dport $PORT meta length 48 counter"
  sleep 2
  as0=$($R nft list chain ip qubes antispoof | grep -o 'packets [0-9]*')
  echo "   conntrack flags: $(ctflags) | rate: $(rate)"
  n=$($C2 python3 $D/vnf-tcp.py inject $CLI $LPORT $DST $PORT)
  sleep 0.5
  as1=$($R nft list chain ip qubes antispoof | grep -o 'packets [0-9]*')
  echo "   $n forged segments from the second qube: router antispoof drop counter $as0 -> $as1 | reached the server: $($S nft list chain ip t in | grep -o 'packets [0-9]*')"
  n=$($C python3 $D/vnf-tcp.py inject $CLI $LPORT $DST $PORT)
  sleep 0.5
  echo "   control, same $n segments sent by the legitimate qube itself: reached the server: $($S nft list chain ip t in | grep -o 'packets [0-9]*') | flags: $(ctflags)"
done
