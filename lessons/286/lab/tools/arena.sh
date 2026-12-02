#!/bin/bash
# arena.sh <file for the k6 summary>: the arena sale, with what each machine is doing while it runs.
# 21,600 buyers arrive at 120 a second for 18,000 seats, and people who only look ask for 1,000 seat maps a second.
set -uo pipefail
cd "$(dirname "$0")/.."
out="$1"
stats() {
  echo "--- $(date +%T), $1 seconds into the sale: each machine's CPU (100% is its one CPU) and memory"
  docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' | grep -E 'tickets-(lb|app1|app2|db|cache|db-standby)-1' | sort
  echo "database connections by state: $(docker compose exec -T db psql -U tickets -d tickets -Atc "SELECT string_agg(state || ' ' || n, ', ') FROM (SELECT state, count(*) AS n FROM pg_stat_activity WHERE datname = 'tickets' AND pid <> pg_backend_pid() GROUP BY state ORDER BY state) t" 2>&1 | tail -1)"
}
docker compose run --rm -T -e EVENT=3 -e BUYERS=21600 -e RATE=120 -e VIEWS=1000 -e WATCH=180 \
  crowd run --quiet --no-color --log-output=none /load/sale.js > "$out" 2>&1 &
sleep 30; stats 30
sleep 30; stats 60
sleep 60; stats 120
wait
echo
sed -n '/TOTAL RESULTS/,$p' "$out"
