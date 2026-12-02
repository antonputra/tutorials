#!/bin/bash
# s5-cpu.sh <label> : CPU seconds each running container of stage 5 has used since it started (its cgroup's own count),
# one line per container. Run it before and after something; the difference is what that something cost each machine.
set -uo pipefail
for c in $(docker ps --format '{{.Names}}' | grep '^pipelines-' | sort); do
  us=$(docker exec "$c" cat /sys/fs/cgroup/cpu.stat 2>/dev/null | awk '$1 == "usage_usec" {print $2}')
  printf '%s %s %s\n' "$1" "${c#pipelines-}" "${us:-0}"
done
