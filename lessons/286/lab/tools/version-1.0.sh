#!/bin/bash
# Version 1.0 of the app: the tree as it is, without the 1.1 change (the live seat count).
# Usage: tools/version-1.0.sh <new empty folder>
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
out="$1"
mkdir -p "$out"
cp -R "$here/app/." "$out/"
rm -f "$out/tickets/live.py"
find "$out" -name __pycache__ -prune -exec rm -rf {} +
sed -i.bak '/^# --- version 1.1/,/^# --- end of version 1.1/d' "$out/tickets/main.py" && rm -f "$out/tickets/main.py.bak"
! grep -q "live" "$out/tickets/main.py"
echo "version 1.0 in $out"
