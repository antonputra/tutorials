#!/bin/bash
# Step 11. It breaks: Friday, 10:00 AM, one server cannot answer everyone. The fix: a load balancer.
#   break        many buyers: one more computer at provider A, to send the load from
#   fix          a private network behind the edge, two app servers on it, and a load balancer
#                that takes the site's address; the one server retires
#   stop-app1    one app server dies
#   start-app1   it comes back
. "$(dirname "$0")/../lib.sh"
ALL="break fix"

phase_break() {
  mkns buyers
  cable buyers eth0 81  ispa to-buyers b3; plug ispa to-buyers customers
  n buyers ip addr add 198.51.100.30/24 dev eth0
  n buyers ip route add default via 198.51.100.1
  echo "nameserver 198.51.100.8" > /etc/netns/buyers/resolv.conf     # the provider's resolver
}

app_start() { start "$1-site" "$1" python3 -u /lab/src/site.py --name "$1" --bind "$2" --port 8080; wait_listen "$1" t 8080; }

phase_fix() {
  # the company's private network: a second switch in the edge router
  switch_in edge private 53 10.0.1.1/24
  mkns app1
  cable app1 eth0 71  edge to-app1 e1; plug edge to-app1 private
  n app1 ip addr add 10.0.1.11/24 dev eth0
  n app1 ip route add default via 10.0.1.1
  mkns app2
  cable app2 eth0 72  edge to-app2 e2; plug edge to-app2 private
  n app2 ip addr add 10.0.1.12/24 dev eth0
  n app2 ip route add default via 10.0.1.1
  app_start app1 10.0.1.11
  app_start app2 10.0.1.12

  # the one server retires; the load balancer takes its address
  stop server-site
  rmns server
  mkns lb
  cable lb eth0 61  edge to-lb c4; plug edge to-lb public            # one card on the public network
  cable lb eth1 62  edge lb-inside e3; plug edge lb-inside private   # one on the private network
  n lb ip addr add 203.0.113.10/24 dev eth0
  n lb ip addr add 10.0.1.10/24 dev eth1
  n lb ip route add default via 203.0.113.1
  n edge ip neigh flush dev public                   # the edge forgets the old server's card
  start lb-haproxy lb haproxy -db -f /lab/conf/lb/haproxy.cfg
  wait_listen lb t 443
  wait_for 20 bash -c 'echo "show stat" | socat stdio /run/netlab/haproxy.sock | grep -c ",UP," | grep -qx 3'
}

phase_stop_app1()  { stop app1-site; }
phase_start_app1() { app_start app1 10.0.1.11; }

run_phases "$@"
