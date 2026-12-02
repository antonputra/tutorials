#!/bin/bash
# s5-nightly-fails.sh <day> <shard> <down seconds> : the plain nightly script, run as cron would run it, while one
# shard is down. The shard is stopped, the script starts 5 s later, and the shard is started again after <down seconds>.
# Then: what the script's exit status and log say, and the warehouse's day against the shards.
# Needs the shards, the file store and the warehouse running.
set -uo pipefail
cd "$(dirname "$0")/.."
day="$1"; shard="$2"; down="$3"
log="pipelines/logs/nightly.log"
wh() { docker exec pipelines-p-warehouse-1 clickhouse-client --format PrettyCompactMonoBlock -q "$1"; }
echo "-- $(date '+%H:%M:%S') before: the warehouse's orders for $day"
wh "SELECT count() AS orders, sum(amount_cents) / 100 AS dollars FROM warehouse.orders WHERE day = '$day'"
echo "-- $(date '+%H:%M:%S') shard $shard goes down for $down s"
tools/s5-dc stop "p-shard$shard" 2>&1 | grep Stopped | sed 's/^ *//'
t0=$(date +%s)
sleep 5
echo "-- $(date '+%H:%M:%S') the timer starts the nightly job: python nightly.py --day $day >> nightly.log 2>&1"
tools/s5-dc run --rm -T p-tools python /pipelines/nightly/nightly.py --day "$day" >> "$log" 2>&1
rc=$?
echo "-- $(date '+%H:%M:%S') the job ended with exit status $rc. Nobody reads it: cron has no address to mail to here."
echo "-- the job's log, its last 12 lines:"
tail -n 12 "$log" | grep -v "Container pipelines-p-tools" | sed 's#File "/usr/local/lib/python3.14/#File "<python>/#'
left=$(( down - ($(date +%s) - t0) )); [ "$left" -gt 0 ] && sleep "$left"
tools/s5-dc up -d --wait "p-shard$shard" 2>&1 | grep -E "Healthy" | sed 's/^ *//'
echo "-- $(date '+%H:%M:%S') shard $shard is back after $(( $(date +%s) - t0 )) s"
echo "-- the warehouse's orders for $day, by shard, and what the shards hold:"
wh "SELECT shard, count() AS orders, sum(amount_cents) / 100 AS dollars FROM warehouse.orders WHERE day = '$day' GROUP BY shard ORDER BY shard"
for n in 0 1 2 3; do docker exec pipelines-p-shard$n-1 psql -U tickets -d tickets -Atc "SELECT 'shard $n holds ' || count(*) || ' orders, \$' || coalesce(sum(e.price_cents) FILTER (WHERE o.status = 'paid'), 0) / 100 || ' paid' FROM orders o JOIN events e ON e.id = o.event_id WHERE o.created_at >= '$day'::timestamp AT TIME ZONE 'America/New_York' AND o.created_at < ('$day'::date + 1)::timestamp AT TIME ZONE 'America/New_York'"; done
echo "-- the promoter's report for $day, from the warehouse, as anyone would read it the next morning:"
wh "SELECT day, count() AS tickets, sum(amount_cents) / 100 AS dollars FROM warehouse.orders WHERE day = '$day' AND status = 'paid' GROUP BY day"
