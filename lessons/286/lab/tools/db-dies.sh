#!/bin/bash
# db-dies.sh <scratch folder>: the database's machine dies in the middle of the arena sale.
# 40 seconds in, the first database is killed. 20 seconds later a person promotes the standby by hand
# and points the two copies of the app at it. The sale goes on.
set -uo pipefail
cd "$(dirname "$0")/.."
tmp="$1"; mkdir -p "$tmp"
q() { docker compose exec -T "$1" psql -U tickets -d tickets -At "${@:2}"; }

docker compose run --rm -T -e EVENT=3 -e BUYERS=21600 -e RATE=120 -e VIEWS=1000 -e WATCH=180 \
  crowd run --quiet --no-color --log-output=none /load/sale.js > "$tmp/k6.txt" 2>&1 &
python3 tools/probe.py http://127.0.0.1:8080/cart 150 0.2 > "$tmp/probe.txt" 2>&1 &

sleep 38
echo "$(tools/now.sh) the standby, as the first database sees it, two seconds before the end:"
q db -c "SELECT '   ' || state || ', ' || sync_state || ', replay lag ' || coalesce(replay_lag::text, 'none') FROM pg_stat_replication"
echo "$(tools/now.sh) paid orders on the first database: $(q db -c "SELECT count(*) FROM orders WHERE status = 'paid'")"
sleep 2
echo "$(tools/now.sh) docker compose kill db      (the database's machine dies)"
docker compose kill db 2>&1 | tail -1
sleep 20
echo "$(tools/now.sh) by hand: promote the standby"
q db-standby -c "SELECT '   pg_promote() answered ' || pg_promote()" -c "SELECT '   still in recovery: ' || pg_is_in_recovery()"
echo "$(tools/now.sh) by hand: point both copies of the app at the new database, and start them again"
cp steps/04c-after-failover.env .env
docker compose up -d app1 app2 2>&1 | grep -E "app[12]" | tail -2
echo "$(tools/now.sh) done"
wait
echo
echo "a request that needs the database (GET /cart), one every 0.2 s; only changes are shown:"
cat "$tmp/probe.txt"
echo
sed -n '/TOTAL RESULTS/,$p' "$tmp/k6.txt"
