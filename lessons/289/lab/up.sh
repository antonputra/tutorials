#!/bin/bash
# up.sh [N]: build the small internet from nothing, up to step N (default 12: all of it).
# It starts by taking away what is there, so it can be run again at any time.
. "$(dirname "$0")/lib.sh"

N=${1:-12}
case "$N" in [1-9]|1[0-2]) ;; *) echo "usage: $0 [1-12]" >&2; exit 2 ;; esac

"$LAB/down.sh" > /dev/null
for s in $(seq 1 "$N"); do
  script=$(echo "$LAB"/steps/"$(printf '%02d' "$s")"-*.sh)
  echo "step $s: $(basename "$script")"
  "$script" all
done
echo "the small internet is up, as it stands after step $N"
