#!/bin/bash
# buy-one.sh <event> <seat> <email> [card device addr]: one purchase by hand, and what it left behind:
# the site's answers, the order's row, the card company's line, and the sale as the event log holds it.
#   tools/buy-one.sh 1 114 maya@example.com card_000123 dev_000123 addr_000123
# On the virtual machines: SERVER=tickets1 [DBVM=db1] tools/buy-one.sh ...
set -uo pipefail
cd "$(dirname "$0")/.."
if [ -n "${SERVER:-}" ]; then
  URL="http://$(multipass info "$SERVER" --format json | python3 -c 'import json, sys; print(list(json.load(sys.stdin)["info"].values())[0]["ipv4"][0])')"
fi
URL="${URL:-http://127.0.0.1:8080}"
event="$1"; seat="$2"; email="$3"
jar="$(mktemp)"; trap 'rm -f "$jar"' EXIT
json=(-H 'Content-Type: application/json')
# The JSON goes into variables first: macOS's bash 3.2 misreads escaped quotes inside "$( ... )".
cart="{\"seat\": $seat}"
body="{\"email\": \"$email\"}"
if [ $# -ge 6 ]; then body="{\"email\": \"$email\", \"card\": \"$4\", \"device\": \"$5\", \"addr\": \"$6\"}"; fi
echo "POST /events/$event/hold  $cart"
answer="$(curl -sS -b "$jar" -c "$jar" "${json[@]}" -d "$cart" -w ' (HTTP %{http_code})' "$URL/events/$event/hold")"
echo "   $answer"
echo "POST /checkout  $body"
answer="$(curl -sS -b "$jar" -c "$jar" "${json[@]}" -d "$body" -w ' (HTTP %{http_code})' "$URL/checkout")"
echo "   $answer"
echo
echo "the order's row in the database:"
if [ -n "${SERVER:-}" ]; then
  tools/vm.sh "${DBVM:-$SERVER}" "PGPASSWORD=tickets psql -h 127.0.0.1 -U tickets -d tickets -X -c \"SELECT id, event_id, seat_id, email, status, card, device, addr FROM orders WHERE email = '$email' ORDER BY id DESC LIMIT 1\"" | grep -vE '^\(|^$'
  tools/vm.sh "$SERVER" 'echo "the card company'"'"'s last line: $(sudo journalctl -u payments-standin --no-pager -o cat | grep charged | tail -1)"'
  exit 0
fi
docker compose exec -T "${DB_SERVICE:-db}" psql -U tickets -d tickets -X \
  -c "SELECT id, event_id, seat_id, email, status, card, device, addr FROM orders WHERE email = '$email' ORDER BY id DESC LIMIT 1" \
  | grep -vE '^\(|^$'
line="$(docker compose logs payments 2>&1 | grep charged | tail -1 | sed -E 's/^payments-1 +\| //')"
echo "the card company's last line: $line"
if docker compose ps --status running --services 2>/dev/null | grep -qx log; then
  end="$(docker compose exec -T log /opt/kafka/bin/kafka-get-offsets.sh --bootstrap-server localhost:9092 --topic sales 2>/dev/null | awk -F: '{print $3}')"
  if [ -n "$end" ] && [ "$end" -gt 0 ]; then
    last="$(docker compose exec -T log /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
      --topic sales --partition 0 --offset $(( end - 1 )) --max-messages 1 --timeout-ms 8000 2>/dev/null | tail -1)"
    echo "the last sale in the event log (record $(( end - 1 )) of 'sales'): $last"
  else
    echo "the event log has no sale yet"
  fi
fi
