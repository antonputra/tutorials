#!/bin/bash
# arena-reports.sh <file for the k6 summary>: the arena sale of tools/arena.sh, with two things more.
# Every buyer who has paid opens "my tickets" at once and looks for the new ticket. And REPORTS promoters (0)
# keep the sales report open: each asks for it again REPORT_EVERY seconds (5) after the answer.
#   REPORTS=60 tools/arena-reports.sh .run/arena.txt
# The crowd: 21,600 buyers arrive at 120 a second for 18,000 seats, and people who only look ask for 1,000 seat
# maps a second. While it runs, each machine's CPU is read three times, and how far behind the replica is.
set -uo pipefail
cd "$(dirname "$0")/.."
out="$1"
reports="${REPORTS:-0}"; every="${REPORT_EVERY:-5}"
crowd="-e EVENT=3 -e BUYERS=21600 -e RATE=120 -e VIEWS=1000 -e WATCH=180 -e LOOK=1 -e REPORTS=$reports -e REPORT_EVERY=$every"
echo "the crowd: docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js"
echo "the read-only pages ask: $(curl -s -o /dev/null -D - 'http://127.0.0.1:8080/tickets?email=nobody@example.com' | tr -d '\r' | awk -F': ' 'tolower($1) == "x-read-from" {print $2}')"
q() { docker compose exec -T "$1" psql -U tickets -d tickets -X -At -c "$2" 2>&1 | tail -1; }
stats() {
  echo "--- $(date +%T), $1 seconds into the sale: each machine's CPU (100% is its one CPU) and memory"
  docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' | grep -E 'tickets-(lb|app1|app2|db|cache|db-standby)-1' | sort
  echo "main database, connections by state: $(q db "SELECT string_agg(state || ' ' || n, ', ') FROM (SELECT state, count(*) AS n FROM pg_stat_activity WHERE datname = 'tickets' AND pid <> pg_backend_pid() AND backend_type = 'client backend' GROUP BY state ORDER BY state) t")"
  echo "the replica, as the main database sees it: $(q db "SELECT state || ', it has replayed everything up to ' || coalesce(replay_lag::text, '0') || ' ago (replay_lag), ' || pg_size_pretty(pg_wal_lsn_diff(pg_current_wal_lsn(), replay_lsn)) || ' of changes not yet replayed' FROM pg_stat_replication WHERE application_name = 'walreceiver'")"
}
# shellcheck disable=SC2086
docker compose run --rm -T $crowd crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
sleep 30; stats 30
sleep 30; stats 60
sleep 60; stats 120
wait
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
