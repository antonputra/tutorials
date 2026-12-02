#!/bin/bash
# buy-one-ticket.sh <address>: one real purchase on the test event, the way a buyer would make it.
set -euo pipefail
url="$1"
jar="$(mktemp)"; trap 'rm -f "$jar"' EXIT
seats="$(curl -fsS -m 5 -b "$jar" -c "$jar" "$url/events/9/seats" | sed -E 's/.*"seats":"([a-z]*)".*/\1/')"
free="${seats%%f*}"; seat=$(( ${#free} + 1 ))
curl -fsS -m 5 -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "{\"seat\": $seat}" "$url/events/9/hold" > /dev/null
answer="$(curl -sS -m 10 -b "$jar" -c "$jar" -H 'Content-Type: application/json' -d "{\"email\": \"pipeline-$(date +%s)@example.com\"}" -w ' HTTP %{http_code}' "$url/checkout")"
echo "   test purchase of seat $seat: $answer"
case "$answer" in *"HTTP 200") exit 0 ;; *) exit 1 ;; esac
