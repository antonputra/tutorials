#!/bin/bash
# Step 8. It breaks: the networks belong to different companies. The fix: BGP.
#   break      three networks instead of one: provider A (the home's), provider B (the
#              company's) and a transit network, cabled to each other; nobody knows the
#              others' addresses
#   fix        routing software (FRRouting) on the three routers; they tell each other
#   withdraw   provider B stops telling its neighbors about 203.0.113.0/24
#   announce   provider B tells them again
#   cut        the cable between provider A and provider B is cut
#   mend       the cable is whole again
#   withdrawn, announced, rerouted, direct: wait for the same four to take effect
. "$(dirname "$0")/../lib.sh"
ALL="break fix"
ROUTERS="ispa ispb transit"

# Ubuntu's AppArmor profile for bgpd (/etc/apparmor.d/bgpd) lets it write only in FRR's own folder,
# /run/frr, and not in the folder of one router among several (-N ispa: /run/frr/ispa). On a Linux
# machine with AppArmor, that profile stops our three bgpd at the start: "Can't create pid lock file".
# So the lab runs a copy of the same program, at a path the profile does not name. Docker Desktop's
# Linux has no AppArmor; there the copy changes nothing.
BGPD=/usr/local/lib/netlab/bgpd

has_route() { n "$1" ip route show "$2" | grep -q "${3:-.}"; }

phase_break() {
  # the company buys its internet from provider B
  n ispa ip link del to-edge                         # (provider A's route to the company goes with the cable)
  mkns ispb; routing_on ispb
  cable edge uplink 51  ispb to-edge 33
  n ispb ip addr add 198.18.3.1/24 dev to-edge
  n edge ip addr add 198.18.3.2/24 dev uplink
  n edge ip route add default via 198.18.3.1
  n ispb ip route add 203.0.113.0/24 via 198.18.3.2

  # the root's and "com"'s name servers are customers of a third network
  n ispa ip link del to-root-dns
  n ispa ip link del to-com-dns
  n ispa ip link del dns-servers
  mkns transit; routing_on transit
  switch_in transit customers 43 192.0.2.1/24
  cable root-dns eth0 45  transit to-root-dns d1; plug transit to-root-dns customers
  n root-dns ip addr add 192.0.2.10/24 dev eth0
  n root-dns ip route add default via 192.0.2.1
  cable com-dns eth0 46  transit to-com-dns d2; plug transit to-com-dns customers
  n com-dns ip addr add 192.0.2.20/24 dev eth0
  n com-dns ip route add default via 192.0.2.1

  # three cables between the three networks
  cable ispa to-ispb 22  ispb to-ispa 31
  n ispa ip addr add 198.18.0.1/24 dev to-ispb
  n ispb ip addr add 198.18.0.2/24 dev to-ispa
  cable ispa to-transit 23  transit to-ispa 41
  n ispa    ip addr add 198.18.1.1/24 dev to-transit
  n transit ip addr add 198.18.1.2/24 dev to-ispa
  cable transit to-ispb 42  ispb to-transit 32
  n transit ip addr add 198.18.2.1/24 dev to-ispb
  n ispb    ip addr add 198.18.2.2/24 dev to-transit
}

phase_fix() {
  local r
  install -D -m 755 /usr/lib/frr/bgpd "$BGPD"
  for r in $ROUTERS; do
    install -d -o frr -g frr "/etc/frr/$r" "/run/frr/$r"
    install -o frr -g frr -m 640 "/lab/conf/$r/frr.conf" "/etc/frr/$r/frr.conf"
    install -o frr -g frr -m 640 /dev/null "/etc/frr/$r/vtysh.conf"
    # FRRouting is three programs a router: mgmtd keeps the configuration, zebra writes
    # the routes into the kernel, bgpd speaks BGP with the neighbors
    start "$r-mgmtd" "$r" /usr/lib/frr/mgmtd -N "$r" --limit-fds 100000 --log stdout
    wait_for 20 test -S "/run/frr/$r/mgmtd.vty"
    start "$r-zebra" "$r" /usr/lib/frr/zebra -N "$r" --limit-fds 100000 --log stdout
    start "$r-bgpd"  "$r" "$BGPD"  -N "$r" --limit-fds 100000 --log stdout
  done
  for r in $ROUTERS; do
    wait_for 20 test -S "/run/frr/$r/zebra.vty" -a -S "/run/frr/$r/bgpd.vty"
    vtysh -N "$r" -b > "$OUT/logs/$r-vtysh.log" 2>&1  # read /etc/frr/<router>/frr.conf into the running programs
  done
  wait_for 90 has_route ispa 203.0.113.0/24 "via 198.18.0.2"
  wait_for 90 has_route ispa 192.0.2.0/24
  wait_for 90 has_route ispb 198.51.100.0/24 "via 198.18.0.1"
  wait_for 90 has_route ispb 192.0.2.0/24
  wait_for 90 has_route transit 198.51.100.0/24
  wait_for 90 has_route transit 203.0.113.0/24
}

bgp_network() {  # bgp_network "" or "no": provider B's one announcement
  vtysh -N ispb -c 'configure terminal' -c 'router bgp 64501' -c 'address-family ipv4 unicast' -c "$1 network 203.0.113.0/24"
}

phase_withdraw() { bgp_network no; phase_withdrawn; }
phase_announce() { bgp_network ""; phase_announced; }
phase_cut()      { n ispa ip link set to-ispb down; phase_rerouted; }
phase_mend()     { n ispa ip link set to-ispb up; phase_direct; }

# the same four, waiting only: for when a capture has already run the command
phase_withdrawn() { wait_for 60 bash -c '! ip netns exec ispa ip route show 203.0.113.0/24 | grep -q .'; }
phase_announced() { wait_for 60 has_route ispa 203.0.113.0/24 "via 198.18.0.2"; }
phase_rerouted()  { wait_for 60 has_route ispa 203.0.113.0/24 "via 198.18.1.2"; }
phase_direct()    { wait_for 300 has_route ispa 203.0.113.0/24 "via 198.18.0.2"; }

run_phases "$@"
