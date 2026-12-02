#!/bin/bash
# arena-bad-minute.sh <down|slow> <file for the k6 summary>: the arena sale, and 30 seconds in, the email
# company has a bad minute. "down": it answers 503 for 60 seconds. "slow": it takes 3 seconds to answer,
# and still sends the email.
set -uo pipefail
cd "$(dirname "$0")/.."
mode="$1"; out="$2"
look() {
  local line="--- $(tools/now.sh), $1 s in: email company $(tools/standin.sh mail GET /stats | python3 -c 'import sys,json; d=json.load(sys.stdin); print(d["mode"] + ", " + str(d["emails"]) + " emails for " + str(d["orders"]) + " orders")')"
  line="$line; paid orders $(docker compose exec -T db psql -U tickets -d tickets -Atc "SELECT count(*) FROM orders WHERE status = 'paid'")"
  if docker compose ps --status running --services 2>/dev/null | grep -qx queue; then
    line="$line; jobs waiting on the queue $(docker compose exec -T queue rabbitmqctl -q list_queues name messages 2>/dev/null | awk '$1 == "tickets" {print $2}')"
  fi
  echo "$line"
}
docker compose run --rm -T -e EVENT=3 -e BUYERS=21600 -e RATE=120 -e VIEWS=1000 -e WATCH=180 \
  crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
sleep 28; look 28
# The JSON goes into a variable first: macOS's bash 3.2 misreads escaped quotes inside "$( ... )".
body="{\"mode\": \"$mode\", \"seconds\": 60}"
echo "$(tools/now.sh) the email company has a bad minute: $(tools/standin.sh mail POST /mode "$body")"
sleep 30; look 60
sleep 35; look 95
sleep 30; look 125
sleep 30; look 155
wait
look "$(( 190 ))"
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
