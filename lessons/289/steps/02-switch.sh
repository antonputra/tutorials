#!/bin/bash
# Step 2. It breaks: a third computer, and a cable has two ends. The fix: a switch.
#   break   the desktop arrives with a card and a cable; the cable's other end has nowhere to go
#   fix     a switch with three ports; every computer's cable goes into one port
. "$(dirname "$0")/../lib.sh"
ALL="break fix"

phase_break() {
  mkns desktop
  # the desktop's cable: one end in its card, the other end lying loose, outside every computer
  ip link add eth0 netns desktop address "$(mac 02)" type veth peer name loose-end address "$(mac a3)"
  n desktop ip link set eth0 up
}

phase_fix() {
  mkns switch
  switch_in switch br0 a0
  n laptop ip link del eth0                          # the one cable between laptop and server goes away
  cable laptop eth0 01  switch port1 a1
  cable server eth0 03  switch port2 a2
  ip link set loose-end netns switch name port3      # the desktop's loose end goes into port 3
  n switch ip link set port3 up
  for port in port1 port2 port3; do plug switch "$port" br0; done
}

run_phases "$@"
