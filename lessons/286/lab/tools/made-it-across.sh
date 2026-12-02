#!/bin/bash
# made-it-across.sh: after the standby was promoted, did the last sales of the dead database reach it?
# The dead database is started again only to be read (nothing points at it any more), and every order it
# had is looked up on the new one.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
docker compose start db > /dev/null 2>&1
for i in $(seq 1 30); do docker compose exec -T db pg_isready -q -U tickets -d tickets -h 127.0.0.1 && break; sleep 1; done
q() { docker compose exec -T "$1" psql -U tickets -d tickets -At "${@:2}"; }
last="$(q db -c "SELECT max(created_at) FROM orders")"
echo "the dead database, read after a restart: $(q db -c "SELECT count(*) FILTER (WHERE status = 'paid') || ' paid orders, ' || count(*) || ' orders in all, the last one written at ' || max(created_at)::time(3) FROM orders")"
q db         -c "SELECT id || ' ' || seat_id || ' ' || email || ' ' || status FROM orders ORDER BY id" | sort > "$tmp/old"
q db-standby -c "SELECT id || ' ' || seat_id || ' ' || email || ' ' || status FROM orders WHERE created_at <= '$last' ORDER BY id" | sort > "$tmp/new"
echo "the promoted standby, orders written up to that moment: $(grep -c ' paid$' "$tmp/new" || true) paid orders, $(wc -l < "$tmp/new" | tr -d ' ') orders in all"
echo "orders the dead database had that the promoted standby does not have, or has in an earlier state: $(comm -23 "$tmp/old" "$tmp/new" | wc -l | tr -d ' ')"
comm -23 "$tmp/old" "$tmp/new" | head -10 | sed 's/^/   dead database: /'
comm -13 "$tmp/old" "$tmp/new" | head -10 | sed 's/^/   promoted standby: /'
echo "the card stand-in, which is outside and saw every charge: $(tools/standin.sh payments GET /stats)"
echo "paid orders on the promoted standby now: $(q db-standby -c "SELECT count(*) FROM orders WHERE status = 'paid'")"
docker compose stop db > /dev/null 2>&1
echo "(the dead database is stopped again)"
