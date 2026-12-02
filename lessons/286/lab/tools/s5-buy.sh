#!/bin/bash
# s5-buy.sh <event> <email> <card> <device> <addr> : one purchase on stage 5's app copy (127.0.0.1:8095), as a buyer
# makes it: the event, the seat map, a free seat held, checkout. Prints the time (Cyprus) and the app's answer.
set -uo pipefail
base=http://127.0.0.1:8095
ev="$1"; email="$2"; card="$3"; device="$4"; addr="$5"
jar=$(mktemp)
curl -s -o /dev/null -c "$jar" -b "$jar" "$base/events/$ev"
for try in 1 2 3 4 5; do
  seat=$(curl -s -b "$jar" "$base/events/$ev/seats" | python3 -c 'import json, random, sys
s = json.load(sys.stdin)["seats"]; free = [i + 1 for i, c in enumerate(s) if c == "f"]; print(random.choice(free))')
  code=$(curl -s -o /dev/null -w '%{http_code}' -c "$jar" -b "$jar" -H 'Content-Type: application/json' -d "{\"seat\": $seat}" "$base/events/$ev/hold")
  [ "$code" = 200 ] && break
done
body="{\"email\": \"$email\", \"card\": \"$card\", \"device\": \"$device\", \"addr\": \"$addr\"}"
answer=$(curl -s -b "$jar" -H 'Content-Type: application/json' -d "$body" "$base/checkout")
echo "$(tools/now.sh)  $email pays with $card: $answer"
rm -f "$jar"
