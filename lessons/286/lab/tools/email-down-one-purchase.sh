#!/bin/bash
# One purchase while the email company is down. The purchase does everything in one request.
set -uo pipefail
cd "$(dirname "$0")/.."
URL="${URL:-http://127.0.0.1:8080}"
jar="$(mktemp)"; trap 'rm -f "$jar"' EXIT
json=(-H 'Content-Type: application/json')
echo "the email company goes down: $(tools/standin.sh mail POST /mode '{"mode": "down", "seconds": 30}')"
curl -sS -b "$jar" -c "$jar" "${json[@]}" -d '{"seat": 114}' "$URL/events/1/hold"; echo
echo
echo "the buyer pays:"
curl -sS -i -b "$jar" -c "$jar" "${json[@]}" -d '{"email": "maya@example.com"}' -w '\n(answered in %{time_total} s)\n' "$URL/checkout" | tr -d '\r' | grep -vE "^(date|server|content-length|x-served-by|content-type):|^$"
echo
echo "the card company's log:   $(docker compose logs payments 2>&1 | grep charged | tail -1 | sed -E 's/^payments-1 +\| //')"
echo "the email company's count: $(tools/standin.sh mail GET /stats)"
echo "the database:"
docker compose exec -T db psql -U tickets -d tickets -c "SELECT o.id AS order, o.email, o.status AS order_status, o.charge_id, s.status AS seat_status FROM orders o JOIN seats s ON s.event_id = o.event_id AND s.seat_id = o.seat_id ORDER BY o.id DESC LIMIT 1" | grep -vE "^\(|^$"
echo "the app's own log, the last line of the error:"
docker compose logs app1 app2 --since 20s 2>&1 | grep -E "httpx\.[A-Za-z]+Error" | tail -1 | sed -E 's/^app[12]-1 +\| /   /'
tools/standin.sh mail POST /mode '{"mode": "ok", "seconds": 0}' > /dev/null
