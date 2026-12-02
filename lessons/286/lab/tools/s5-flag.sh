#!/bin/bash
# s5-flag.sh hold|free|show : stage 5's use of the lab's .heavy-run flag.
#   hold  waits until no one holds the flag, then writes "stage5" into it
#   free  removes the flag, only if stage 5 holds it
# While stage 4 runs, stage 5 holds the flag whenever any of its containers runs (the brief).
set -u
flag="$(cd "$(dirname "$0")/.." && pwd)/.heavy-run"
case "${1:-show}" in
  hold)
    while [ -e "$flag" ] && [ "$(cat "$flag" 2>/dev/null)" != "stage5" ]; do sleep 5; done
    echo stage5 > "$flag"; echo "flag held by stage5 at $(date '+%H:%M:%S')";;
  free)
    if [ "$(cat "$flag" 2>/dev/null)" = "stage5" ]; then rm -f "$flag"; echo "flag freed at $(date '+%H:%M:%S')"; fi;;
  *) cat "$flag" 2>/dev/null || echo "free";;
esac
