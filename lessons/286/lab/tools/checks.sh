#!/bin/bash
# checks.sh <event>: what a sale left behind, read from the database and the two stand-ins.
set -euo pipefail
cd "$(dirname "$0")/.."
event="${1:-1}"
docker compose exec -T "${DB_SERVICE:-db}" psql -U tickets -d tickets \
  -c "SELECT status, count(*) AS seats FROM seats WHERE event_id = $event GROUP BY status ORDER BY status" \
  -c "SELECT status, count(*) AS orders FROM orders WHERE event_id = $event GROUP BY status ORDER BY status" \
  -c "SELECT count(*) AS seats_sold_twice FROM (SELECT seat_id FROM orders WHERE event_id = $event AND status = 'paid' GROUP BY seat_id HAVING count(*) > 1) t" \
  -c "SELECT min(paid_at)::time(1) AS first_sale, max(paid_at)::time(1) AS last_sale, date_trunc('milliseconds', max(paid_at) - min(paid_at)) AS took FROM orders WHERE event_id = $event AND status = 'paid'"
echo "the card stand-in:  $(tools/standin.sh payments GET /stats)"
echo "the email stand-in: $(tools/standin.sh mail GET /stats)"
