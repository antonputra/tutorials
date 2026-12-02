#!/bin/bash
# presale.sh: the stadium tour before its public sale (db/presale.sql). First every seat is free and there are
# no orders; then nights 2 to 5 and 45,000 seats of night 1 are sold, three to a fan: 285,000 orders.
# The last 15,000 seats of night 1 are what tools/stadium.sh and tools/stadium-copies.sh put on sale.
set -euo pipefail
cd "$(dirname "$0")/.."
tools/reset.sh > /dev/null
docker compose exec -T "${DB_SERVICE:-db}" psql -U tickets -d tickets -X -q -f /lab-db/presale.sql
docker compose exec -T "${DB_SERVICE:-db}" psql -U tickets -d tickets -X -Atc "SELECT 'presale: ' || count(*) || ' orders in the database, ' || (SELECT count(*) FROM seats WHERE event_id = 4 AND status = 'free') || ' seats of night 1 still free; indexes on orders: ' || (SELECT string_agg(indexname, ', ') FROM pg_indexes WHERE tablename = 'orders') FROM orders"
