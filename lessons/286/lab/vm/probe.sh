#!/bin/bash
# probe.sh <url> [seconds between]: is the site there? One request every quarter of a second, each given one
# second to answer. A line per request: the time, the status (000: no answer), the seconds it took.
url="$1"; every="${2:-0.25}"
while true; do
  printf '%s ' "$(date +%T.%3N)"
  curl -s -o /dev/null -m 1 -w '%{http_code} %{time_total}\n' "$url"
  sleep "$every"
done
