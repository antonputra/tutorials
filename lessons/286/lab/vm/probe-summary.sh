#!/bin/bash
# probe-summary.sh <label>: what the two probes of a run saw (vm/probe.sh, one request every quarter of a second,
# each given one second): how many requests got no answer, every change between answering and not answering,
# and the longest stretch with no answer.
label="$1"; cd ~/runs || exit 1
for what in app app-and-database; do
  file="$label-probe-$what.txt"
  [ -f "$file" ] || continue
  case "$what" in app) echo "GET /healthz (the app alone):" ;; *) echo "GET /events/1/seats (the app asks the database):" ;; esac
  awk '{ n++; if ($2 != "200") { bad++; if (!gap) { gap = 1; from = $1 } to = $1 }
         else { if (gap) { printf "    no answer from %s to %s\n", from, to; gap = 0 } if ($3 > slow) { slow = $3; st = $1 } } }
       END { if (gap) printf "    no answer from %s to %s (the end of the watch)\n", from, to
             printf "  %d requests, %d with no answer within one second; the slowest answer took %.3f s%s\n", n, bad + 0, slow, (slow > 0.2 ? " at " st : "") }' "$file"
done
