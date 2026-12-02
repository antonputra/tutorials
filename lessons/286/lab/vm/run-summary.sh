#!/bin/bash
# run-summary.sh <label>: what this machine did during a run of tools/vm-sale.sh, from the two logs the run
# kept in ~/runs: watch-memory.sh's line a second, and vmstat's.
label="$1"; cd ~/runs || exit 1
echo "$(hostname), from $(cat "$label.start") to $(cat "$label.end" 2> /dev/null || echo "(still running)")"
awk '$2 == "available" {a = $3; h = $7; p = $NF; sub(/%/, "", p)
      if (min == "" || a < min) { min = a; at = $1 }
      if (h > peak) { peak = h; pat = $1 }
      if (p + 0 > pmax) pmax = p + 0
      n++ }
     END { printf "  memory: %d lines; the least available was %d MB at %s; the second program held at most %d MB%s; waiting for memory peaked at %.2f%%\n",
                  n, min, at, peak, (peak > 0 ? " at " pat : ""), pmax }' "$label-memory.txt"
# vmstat -t -w: r b swpd free buff cache si so bi bo in cs us sy id wa st gu date time
awk 'NR > 3 && $1 ~ /^[0-9]+$/ { u = $13 + $14; if (u > m) { m = u; mt = $NF }
       if (u >= 90) busy++; if ($16 > w) { w = $16; wt = $NF }; if ($2 > b) b = $2; if ($9 > bi) bi = $9; n++ }
     END { printf "  CPU: %d seconds watched; the busiest second was %d%% (user + system) at %s; seconds at 90%% or more: %d\n", n, m, mt, busy + 0
           printf "  disk: the most a second spent waiting for the disk was %d%% of the CPU%s; the most read in a second %d kB; at most %d programs blocked\n", w, (w > 0 ? " at " wt : ""), bi, b }' "$label-vmstat.txt"
