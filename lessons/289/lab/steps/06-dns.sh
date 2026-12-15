#!/bin/bash
# Step 6. It breaks: nobody remembers an address. The fix: DNS.
#   network   the small internet grows: provider A between the home and the company,
#             the company's own router and network, and a network for two name servers
#   dns       four name servers start: the root, "com", the company's own (ns1), and the
#             provider's resolver; the home router learns whom to ask
. "$(dirname "$0")/../lib.sh"
ALL="network dns"

phase_network() {
  # provider A: a router with a switch for its customers
  mkns ispa; routing_on ispa
  switch_in ispa customers 21 198.51.100.1/24

  # the home router's outside cable now goes to the provider, who gives it one public address
  n home ip link del wan                             # (the server's end of the old cable goes too)
  cable home wan 12  ispa to-home b1; plug ispa to-home customers
  n home ip addr add 198.51.100.20/24 dev wan
  n home ip route add default via 198.51.100.1

  # the provider's resolver
  mkns resolver
  cable resolver eth0 25  ispa to-resolver b2; plug ispa to-resolver customers
  n resolver ip addr add 198.51.100.8/24 dev eth0
  n resolver ip route add default via 198.51.100.1

  # the company: its own router (edge), and behind it its public network
  mkns edge; routing_on edge
  cable edge uplink 51  ispa to-edge 24
  n ispa ip addr add 198.18.3.1/24 dev to-edge
  n edge ip addr add 198.18.3.2/24 dev uplink
  n edge ip route add default via 198.18.3.1
  switch_in edge public 52 203.0.113.1/24
  n ispa ip route add 203.0.113.0/24 via 198.18.3.2

  cable server eth0 03  edge to-server c1; plug edge to-server public
  n server ip addr add 203.0.113.10/24 dev eth0
  n server ip route add default via 203.0.113.1

  mkns ns1
  cable ns1 eth0 55  edge to-ns1 c2; plug edge to-ns1 public
  n ns1 ip addr add 203.0.113.2/24 dev eth0
  n ns1 ip route add default via 203.0.113.1

  # two more name servers, somewhere else on the internet: the root and "com"
  switch_in ispa dns-servers 26 192.0.2.1/24
  mkns root-dns
  cable root-dns eth0 45  ispa to-root-dns b5; plug ispa to-root-dns dns-servers
  n root-dns ip addr add 192.0.2.10/24 dev eth0
  n root-dns ip route add default via 192.0.2.1
  mkns com-dns
  cable com-dns eth0 46  ispa to-com-dns b6; plug ispa to-com-dns dns-servers
  n com-dns ip addr add 192.0.2.20/24 dev eth0
  n com-dns ip route add default via 192.0.2.1

  # One line no real provider has: the way to the home's own, private network.
  # Step 7 takes it away.
  n ispa ip route add 192.168.1.0/24 via 198.51.100.20
}

named_start() {
  mkdir -p "$RUN/$1"
  start "$1-named" "$1" named -4 -g -c "/lab/conf/$1/named.conf"
  wait_listen "$1" u 53
}

phase_dns() {
  named_start root-dns
  named_start com-dns
  named_start ns1
  named_start resolver
  # the home router: the same DHCP as before, and now it knows which server to ask
  start home-dnsmasq home dnsmasq --keep-in-foreground --conf-file=/lab/conf/home/dnsmasq.conf --server=198.51.100.8
  wait_listen home u 53
}

run_phases "$@"
