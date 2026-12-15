#!/bin/bash
# down.sh: take the small internet away. It removes only what the lab made.
. "$(dirname "$0")/lib.sh"

for ns in $ALL_NS; do rmns "$ns"; done
ip link del loose-end 2>/dev/null || true

# the lab's certificate authority leaves this machine's list of trusted authorities
if [ -e /usr/local/share/ca-certificates/small-internet-lab.crt ]; then
  rm -f /usr/local/share/ca-certificates/small-internet-lab.crt
  update-ca-certificates --fresh > /dev/null 2>&1 || true
fi

for r in ispa ispb transit; do rm -rf "/etc/frr/$r" "/run/frr/$r"; done
rm -rf "$RUN" "$STATE" "$OUT" /usr/local/lib/netlab
echo "the small internet is gone"
