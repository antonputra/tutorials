#!/bin/bash
# down.sh: take the small network away. It removes only what the exercise made.
. "$(dirname "$0")/lib.sh"

for ns in $ALL_NS; do rmns "$ns"; done
ip link del loose-end 2>/dev/null || true
rm -rf "$RUN" "$OUT"
echo "the small network is gone"
