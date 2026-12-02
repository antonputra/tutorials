#!/bin/bash
# s6-frozen-sale.sh <table> "<column and type>" <hold seconds> [lock_timeout] : the frozen sale with a crowd.
# The arena sale on stage 6's own copy of the app (compose.data.yaml): k6 with the lab's load/sale.js, buyers
# arriving at RATE a second (40) for SALE seconds (60). Twelve seconds in, tools/s6-frozen.sh runs: a report keeps
# <table> open, and the ALTER waits behind it. Then the crowd's summary and the purchases of each second, from the
# database's own record (paid_at, shown in the Mac's time zone).
set -uo pipefail
cd "$(dirname "$0")/.."
rate="${RATE:-40}"; sale="${SALE:-60}"
dc="docker compose -f compose.data.yaml"
tmp="$(mktemp -d)"
$dc exec -T s6-db psql -U tickets -d tickets -X -q < db/reset.sql
for s in s6-payments s6-mail; do
  $dc exec -T $s python -c 'import urllib.request; urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:9000/reset", method="POST"))'
done
echo "$(tools/now.sh)  reset: every seat free, no orders. The arena sale starts: $rate buyers a second for $sale s ($((rate * sale)) buyers, 18,000 seats)"
docker run --rm --name s6-crowd --network stage6_default -v "$PWD/load:/load:ro" \
  -e BASE=http://s6-app:8000 -e EVENT=3 -e BUYERS=$((rate * sale)) -e RATE="$rate" \
  grafana/k6:2.4.0 run --quiet --no-color --log-output=none /load/sale.js > "$tmp/k6.txt" 2>&1 &
kpid=$!
sleep 12
S6_URLS="http://127.0.0.1:8090/events/3 http://127.0.0.1:8090/events/3/seats http://127.0.0.1:8090/healthz" \
  tools/s6-frozen.sh "$@"
wait $kpid
echo
echo "$(tools/now.sh)  the crowd's summary (k6):"
grep -vE '^\s*$' "$tmp/k6.txt"
echo
echo "purchases each second, from the database (paid_at in the Mac's time, Europe/Nicosia):"
$dc exec -T s6-db psql -U tickets -d tickets -X -c "
SELECT to_char(date_trunc('second', paid_at AT TIME ZONE 'Europe/Nicosia'), 'HH24:MI:SS') AS second, count(*) AS paid
FROM orders WHERE status = 'paid' GROUP BY 1 ORDER BY 1;" -c "
SELECT status, count(*) FROM orders GROUP BY status ORDER BY status;" -c "
SELECT count(*) AS seats_sold_twice FROM (SELECT seat_id FROM orders WHERE status = 'paid' GROUP BY event_id, seat_id HAVING count(*) > 1) t;"
for s in s6-payments s6-mail; do
  echo "$s: $($dc exec -T $s python -c 'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:9000/stats").read().decode())')"
done
rm -rf "$tmp"
