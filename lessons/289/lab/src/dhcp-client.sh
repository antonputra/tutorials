#!/bin/sh
# udhcpc runs this script when something happens to its lease, and hands it the
# server's answer in variables: $ip, $subnet, $mask, $router, $dns, $lease, $interface.
case "$1" in
  deconfig)                                   # no lease (yet): no address
    ip addr flush dev "$interface"
    ip link set "$interface" up
    ;;
  bound|renew)                                # the server said yes: use the four settings
    ip addr flush dev "$interface"
    ip addr add "$ip/$mask" dev "$interface"
    ip route add default via "$router" dev "$interface"
    : > /etc/resolv.conf
    for server in $dns; do echo "nameserver $server" >> /etc/resolv.conf; done
    echo "settings: address $ip, mask $subnet, router $router, DNS server $dns, for $lease seconds"
    ;;
esac
