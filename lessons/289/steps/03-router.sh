#!/bin/bash
# Step 3. It breaks: the server is in another building, on another network. The fix: a router.
#   break   the server leaves the switch; every computer gets an IP address, typed by hand
#   fix     a router (the namespace "home") with one card in each network, and a default
#           gateway on every computer
. "$(dirname "$0")/../lib.sh"
ALL="break fix"

phase_break() {
  n server ip link del eth0                          # unplug the server from the switch
  ip link add eth0 netns server address "$(mac 03)" type veth peer name loose-end address "$(mac 12)"
  n server ip link set eth0 up                       # its new cable ends nowhere yet
  n laptop  ip addr add 192.168.1.10/24 dev eth0
  n desktop ip addr add 192.168.1.11/24 dev eth0
  n server  ip addr add 203.0.113.10/24 dev eth0
}

phase_fix() {
  mkns home
  cable home lan 11  switch port2 a2                 # one card in the laptop's network ...
  plug switch port2 br0
  ip link set loose-end netns home name wan          # ... and one at the end of the server's cable
  n home ip link set wan up
  n home ip addr add 192.168.1.1/24 dev lan
  n home ip addr add 203.0.113.1/24 dev wan
  routing_on home                                    # pass packets from one card to the other
  n laptop  ip route add default via 192.168.1.1
  n desktop ip route add default via 192.168.1.1
  n server  ip route add default via 203.0.113.1
}

run_phases "$@"
