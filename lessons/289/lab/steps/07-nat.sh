#!/bin/bash
# Step 7. It breaks: the home uses private addresses. The fix: NAT in the home router.
#   break      the provider forgets the way to 192.168.1.0/24, as every real provider does
#   fix        the home router rewrites the source of every packet that leaves (masquerade)
#   ipv6-on    for one minute: IPv6 addresses from the laptop to the server, and no NAT
#   ipv6-off   IPv6 goes away again, so the later captures show IPv4 only
. "$(dirname "$0")/../lib.sh"
ALL="break fix"
V6="laptop home ispa edge server"

phase_break() { n ispa ip route del 192.168.1.0/24; }
phase_fix()   { n home nft -f /lab/conf/home/nat.nft; }

phase_ipv6_on() {
  local ns
  for ns in $V6; do n "$ns" sysctl -qw net.ipv6.conf.all.disable_ipv6=0 net.ipv6.conf.default.disable_ipv6=0; done
  for ns in home ispa edge; do n "$ns" sysctl -qw net.ipv6.conf.all.forwarding=1; done
  n laptop ip -6 addr add 2001:db8:1::10/64   dev eth0 nodad     # the home's own network
  n home   ip -6 addr add 2001:db8:1::1/64    dev lan nodad
  n home   ip -6 addr add 2001:db8:100::20/64 dev wan nodad      # provider A's network
  n ispa   ip -6 addr add 2001:db8:100::1/64  dev customers nodad
  n ispa   ip -6 addr add 2001:db8:3::1/64    dev to-edge nodad  # the provider to the company
  n edge   ip -6 addr add 2001:db8:3::2/64    dev uplink nodad
  n edge   ip -6 addr add 2001:db8:203::1/64  dev public nodad   # the company's network
  n server ip -6 addr add 2001:db8:203::10/64 dev eth0 nodad
  n laptop ip -6 route add default via 2001:db8:1::1
  n home   ip -6 route add default via 2001:db8:100::1
  n ispa   ip -6 route add 2001:db8:1::/64 via 2001:db8:100::20  # the provider routes the home's own network
  n ispa   ip -6 route add 2001:db8:203::/64 via 2001:db8:3::2
  n edge   ip -6 route add default via 2001:db8:3::1
  n server ip -6 route add default via 2001:db8:203::1
  # the first packets wait while every hop finds its neighbor; let that pass before the captures
  wait_for 20 n laptop ping -c 1 -W 1 2001:db8:203::10
}

phase_ipv6_off() {
  local ns
  for ns in $V6; do n "$ns" sysctl -qw net.ipv6.conf.all.disable_ipv6=1 net.ipv6.conf.default.disable_ipv6=1; done
  for ns in home ispa edge; do n "$ns" sysctl -qw net.ipv6.conf.all.forwarding=0; done
}

run_phases "$@"
