#!/bin/bash
# watch-memory.sh [program]: one line a second: the time, the memory this machine still has to give, how much the
# named program holds (sales-report), and how long programs waited for memory in the last ten seconds
# (the kernel's "pressure" number). It starts no other program while it runs, so a machine that is out of
# memory cannot keep it from its next line by failing to start one. For a program made of many copies the
# number is the sum over the copies, and the memory they share is counted once for each.
name="${1:-sales-report}"
fifo="$(mktemp -u)"; mkfifo "$fifo"; exec 3<> "$fifo"; rm -f "$fifo"
while :; do
  avail=0
  while read -r key value _; do
    if [ "$key" = "MemAvailable:" ]; then avail=$value; break; fi
  done < /proc/meminfo
  held=0
  for dir in /proc/[0-9]*; do
    comm=""; { read -r comm < "$dir/comm"; } 2> /dev/null || continue     # a program may end while we look
    [ "$comm" = "$name" ] || continue
    { while read -r key value _; do
        if [ "$key" = "VmRSS:" ]; then held=$(( held + value )); break; fi
      done < "$dir/status"; } 2> /dev/null
  done
  some=""; read -r _ some _ < /proc/pressure/memory
  printf '%(%H:%M:%S)T  available %5d MB   %s holds %5d MB   waiting for memory: %s%%\n' -1 \
    $(( avail / 1024 )) "$name" $(( held / 1024 )) "${some#avg10=}"
  read -r -t 1 -u 3 _ || true
done
