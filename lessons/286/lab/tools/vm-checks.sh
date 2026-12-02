#!/bin/bash
# vm-checks.sh <event>: what a sale on the virtual machines left behind, read from the database and the stand-ins.
#   SERVER  the machine with the app and the stand-ins   tickets1
#   DBVM    the machine with the database                the same as SERVER
set -euo pipefail
cd "$(dirname "$0")/.."
event="${1:-2}"
server="${SERVER:-tickets1}"; dbvm="${DBVM:-$server}"
tools/vm.sh "$dbvm" "PGPASSWORD=tickets psql -h 127.0.0.1 -U tickets -d tickets -X \
  -c \"SELECT status, count(*) AS seats FROM seats WHERE event_id = $event GROUP BY status ORDER BY status\" \
  -c \"SELECT status, count(*) AS orders FROM orders WHERE event_id = $event GROUP BY status ORDER BY status\" \
  -c \"SELECT count(*) AS seats_sold_twice FROM (SELECT seat_id FROM orders WHERE event_id = $event AND status = 'paid' GROUP BY seat_id HAVING count(*) > 1) t\" \
  -c \"SELECT min(paid_at)::time(1) AS first_sale, max(paid_at)::time(1) AS last_sale, date_trunc('milliseconds', max(paid_at) - min(paid_at)) AS took FROM orders WHERE event_id = $event AND status = 'paid'\" \
  -c \"SELECT 'the database has been up since ' || pg_postmaster_start_time()::timestamp(0) AS database\"" | grep -vE '^\(|^$'
tools/vm.sh "$server" 'echo "the card stand-in:  $(curl -s http://127.0.0.1:9001/stats)"; echo "the email stand-in: $(curl -s http://127.0.0.1:9002/stats)"'
