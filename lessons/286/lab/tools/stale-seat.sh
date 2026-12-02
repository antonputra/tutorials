#!/bin/bash
# The cache's trap, shown on one seat: buyer A buys Row F, Seat 14 of the club; buyer B's seat map,
# from the cache, still shows it free; B asks for it and the database says no.
set -euo pipefail
URL="${URL:-http://127.0.0.1:8080}"
a="$(mktemp)"; b="$(mktemp)"; trap 'rm -f "$a" "$b"' EXIT
seat() {  # the seat map as buyer B sees it: where it came from, how old it is, and the letter for seat 114
  curl -sS -D - -b "$b" -c "$b" "$URL/events/1/seats" | tr -d '\r' | python3 -c '
import sys, json
head, _, body = sys.stdin.read().partition("\n\n")
cache = [l.split(": ")[1] for l in head.split("\n") if l.lower().startswith("x-cache")]
d = json.loads(body)
print("   seat map from the", "cache" if cache == ["HIT"] else "database", "(X-Cache: %s)," % (cache[0] if cache else "none"),
      d["age_seconds"], "seconds old: seat 114 is", {"f": "FREE", "h": "HELD", "s": "SOLD"}[d["seats"][113]], "and", d["free"], "seats are free")'
}
json=(-H 'Content-Type: application/json')
echo "1. Buyer B opens the seat map."; seat
echo "2. Buyer A picks Row F, Seat 14 and pays."
curl -sS -b "$a" -c "$a" "${json[@]}" -d '{"seat": 114}' "$URL/events/1/hold" > /dev/null
echo "   $(curl -sS -b "$a" -c "$a" "${json[@]}" -d '{"email": "buyer-a@example.com"}' "$URL/checkout")"
echo "3. Buyer B looks at the seat map again, right away."; seat
echo "4. Buyer B asks for Row F, Seat 14."
echo "   $(curl -sS -o /dev/stdout -w ' (HTTP %{http_code})' -b "$b" -c "$b" "${json[@]}" -d '{"seat": 114}' "$URL/events/1/hold")"
echo "5. What the database says:"
docker compose exec -T db psql -U tickets -d tickets -Atc "SELECT '   seat 114: ' || s.status || ', order ' || o.id || ', ' || o.email FROM seats s JOIN orders o ON o.id = s.order_id WHERE s.event_id = 1 AND s.seat_id = 114"
sleep 2.2
echo "6. Two seconds later, buyer B looks again."; seat
