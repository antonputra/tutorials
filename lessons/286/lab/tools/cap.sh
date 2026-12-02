#!/bin/bash
# cap.sh <evidence dir> <NN-name.txt> '<command>': one capture on this computer, for the lab's Docker stages.
# The command goes on the file's first line and its output below, unchanged. A capture is never overwritten.
# Each one gets a row in <evidence dir>/index.tsv: file, command, start time, exit status.
# The command runs in the lab's folder, so "docker compose ..." finds compose.yaml. CAP_TAIL lines are shown (12).
set -uo pipefail
[ $# -eq 3 ] || { echo "usage: cap.sh <evidence dir> <NN-name.txt> '<command>'" >&2; exit 2; }
dir="$1"; name="$2"; cmd="$3"
lab="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$dir"
dir="$(cd "$dir" && pwd)"
out="$dir/$name"
if [ -e "$out" ]; then echo "cap.sh: $out exists, not overwritten" >&2; exit 99; fi
start="$(date '+%Y-%m-%d %H:%M:%S %Z')"
printf '$ %s\n' "$cmd" > "$out"
(cd "$lab" && bash -c "$cmd") >> "$out" 2>&1
rc=$?
printf '%s\t%s\t%s\t%s\n' "$name" "$cmd" "$start" "$rc" >> "$dir/index.tsv"
tail -n "${CAP_TAIL:-12}" "$out"
echo "[cap: $name exit=$rc at $start]"
exit 0
