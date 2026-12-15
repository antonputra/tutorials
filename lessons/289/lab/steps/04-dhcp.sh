#!/bin/bash
# Step 4. It breaks: a new laptop has no settings. The fix: DHCP from the home router.
#   break     the laptop and the desktop lose what was typed in: no address, no gateway
#   dnsmasq   the home router starts its DHCP server
#   laptop    the laptop asks, and uses the answer
#   desktop   the desktop does the same
. "$(dirname "$0")/../lib.sh"
ALL="break dnsmasq laptop desktop"

phase_break() {
  n laptop  ip addr flush dev eth0                   # the routes through the card go with the address
  n desktop ip addr flush dev eth0
}

phase_dnsmasq() {
  start home-dnsmasq home dnsmasq --keep-in-foreground --conf-file=/lab/conf/home/dnsmasq.conf
  wait_listen home u 67
}

phase_laptop()  { n laptop  $DHCP_CLIENT -x hostname:laptop; }
phase_desktop() { n desktop $DHCP_CLIENT -x hostname:desktop; }

run_phases "$@"
