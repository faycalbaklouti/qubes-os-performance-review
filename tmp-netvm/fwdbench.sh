#!/bin/bash
# Forwarding-path microbenchmark of the upstream Qubes netvm nftables ruleset, run in private network
# namespaces on the AWS host (non-nested Linux, NOT a Qubes system). Nothing outside the nvp-* namespaces
# is touched; everything is removed at exit.
# usage: sudo bash fwdbench.sh SRC_DIR MIB REPS SENDCPU RECVCPU
set -u
SRC=$1; MB=${2:-512}; REPS=${3:-3}; SC=${4:-14}; RC=${5:-15}
NET=$SRC/qubes-core-agent-linux/network
CLI=10.137.99.2; GW=10.137.99.1
cleanup() { ip netns del nvp-cli 2>/dev/null; ip netns del nvp-rtr 2>/dev/null; ip netns del nvp-srv 2>/dev/null; }
trap cleanup EXIT
cleanup
R="ip netns exec nvp-rtr"
ip netns add nvp-cli; ip netns add nvp-rtr; ip netns add nvp-srv
ip link add c0 netns nvp-cli type veth peer name vif99.0 netns nvp-rtr
ip link add vsrv0 netns nvp-rtr type veth peer name s0 netns nvp-srv
$R sysctl -qw net.ipv4.ip_forward=1
$R sh -c "echo 1 > /proc/sys/net/ipv4/conf/vif99.0/proxy_arp"
$R ip link set lo up
$R ip addr add $GW/32 dev vif99.0
$R ip link set dev vif99.0 group 2 up
$R ip route add $CLI dev vif99.0
$R ip addr add 192.168.77.1/24 dev vsrv0
$R ip link set dev vsrv0 group 1 up
ip -n nvp-cli link set lo up; ip -n nvp-cli addr add $CLI/32 dev c0; ip -n nvp-cli link set c0 up
ip -n nvp-cli route add $GW dev c0; ip -n nvp-cli route add default via $GW dev c0
ip -n nvp-srv link set lo up; ip -n nvp-srv addr add 192.168.77.2/24 dev s0; ip -n nvp-srv link set s0 up
ip -n nvp-srv route add default via 192.168.77.1

load_qubes_ruleset() {
  $R nft -f $NET/qubes-ipv4.nft || exit 1
  $R nft -f $NET/qubes-antispoof.nft || exit 1
  # qubes-setup-dnat-to-ns (nat prerouting; only consulted for new connections)
  $R nft -f - <<EOF || exit 1
table ip qubes {
  chain dnat-dns {
    type nat hook prerouting priority dstnat; policy accept;
    ip daddr 10.139.1.1 udp dport 53 dnat to 192.168.77.53
    ip daddr 10.139.1.1 tcp dport 53 dnat to 192.168.77.53
    ip daddr 10.139.1.2 udp dport 53 dnat to 192.168.77.54
    ip daddr 10.139.1.2 tcp dport 53 dnat to 192.168.77.54
  }
}
EOF
  # qubesagent/firewall.py: init(), create_chain(), prepare_rules() for the default "accept" policy,
  # update_connected_ips()
  $R nft -f - <<EOF || exit 1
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
  }
  chain qubes-forward {
    ip saddr $CLI jump qbs-10-137-99-2
  }
}
flush set ip qubes-firewall dns-addr
add element ip qubes-firewall dns-addr { 10.139.1.1, 10.139.1.2 }
flush chain ip qubes-firewall qbs-10-137-99-2
table ip qubes-firewall {
  chain qbs-10-137-99-2 {
    accept
  }
  chain prerouting {
    iifname != "vif*" ip saddr { $CLI } drop
  }
  chain postrouting {
    oifname != "vif*" ip daddr { $CLI } drop
  }
}
EOF
  $R nft "add element ip qubes allowed { \"vif99.0\" . $CLI }
add element ip qubes downstream { $CLI }" || exit 1
}
load_flowtable() {  # verbatim from network/vif-route-qubes (online)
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
}
offl() {
  ip netns exec nvp-cli ethtool -K c0 tso $1 gso $1 >/dev/null 2>&1
  $R ethtool -K vif99.0 gro $1 >/dev/null 2>&1
}
run() {  # $1 label
  for w in gso nogso; do
    if [ $w = gso ]; then offl on; else offl off; fi
    for r in $(seq $REPS); do
      ip netns exec nvp-srv taskset -c $RC python3 /tmp/nvp-tcpx.py recv 5201 1 > /tmp/nvp-recv.out 2>&1 &
      rp=$!; sleep 0.5
      out=$(python3 /tmp/nvp-cpu.py $SC $RC ip netns exec nvp-cli taskset -c $SC python3 /tmp/nvp-tcpx.py send 192.168.77.2 5201 $MB)
      wait $rp
      echo "RESULT $1 $w $out"
    done
  done
}
load_qubes_ruleset
load_flowtable
echo "ruleset lines in router ns: $($R nft list ruleset | wc -l)"
run qubes-default-flowtable
echo "slow-path packets seen by accel chain: $($R nft list chain inet qubes-nat-accel qubes-accel | grep -o 'packets [0-9]*')"
$R nft delete table inet qubes-nat-accel
run qubes-no-flowtable
$R nft flush ruleset
run reference-no-netfilter
