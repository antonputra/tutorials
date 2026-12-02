#!/bin/bash
# oom-scores.sh: who would Linux end first if this machine ran out of memory? The lab's programs, each with the
# memory it holds, the adjustment its service asked for (oom_score_adj, -1000 to 1000) and the kernel's own
# score (oom_score): the highest score goes first.
printf '%7s  %-13s %9s  %13s  %9s  %s\n' PID PROGRAM MEMORY oom_score_adj oom_score WHAT
for dir in /proc/[0-9]*; do
  pid="${dir#/proc/}"
  comm="$(cat "$dir/comm" 2> /dev/null)" || continue
  case "$comm" in postgres | python3 | sales-report) ;; *) continue ;; esac
  rss="$(awk '/^VmRSS/ {print $2}' "$dir/status" 2> /dev/null)"
  what="$(tr '\0' ' ' < "$dir/cmdline" 2> /dev/null | sed -E 's|/usr/lib/postgresql/[0-9]+/bin/postgres .*|postgres (the first process: it starts all the others)|; s|/usr/bin/python3 -m uvicorn ||; s| --host.*||; s|^postgres: [0-9]+/main: ||' | cut -c1-60)"
  printf '%7s  %-13s %6s MB  %13s  %9s  %s\n' "$pid" "$comm" "$(( ${rss:-0} / 1024 ))" \
    "$(cat "$dir/oom_score_adj" 2> /dev/null)" "$(cat "$dir/oom_score" 2> /dev/null)" "$what"
done | sort -k6,6nr -k4,4nr
