#!/bin/bash
# cap.sh <NN-name.txt> '<command>'
# Runs a command from the lab folder and keeps what it prints, in the evidence folder
# (EVIDENCE, or out/evidence). Line 1 of a capture is the command,
# then everything it printed, then its exit code. A capture is never written over.
set -u
cd "$(dirname "$0")"
out="${EVIDENCE:-out/evidence}/$1"
mkdir -p "$(dirname "$out")"
[ -e "$out" ] && { echo "cap.sh: $out exists already; pick a new name" >&2; exit 1; }
{ printf '$ %s\n' "$2"; bash -c "$2" 2>&1 < /dev/null; printf '[exit %s]\n' "$?"; } > "$out"
cat "$out"
