#!/bin/bash
# shards.sh <databases|reset|checks|time|cpu>: the same question to every database that has seats and orders.
# With shards (SHARD_URLS in .env) those are the shards; without, the one main database.
#   tools/shards.sh reset       every seat free, no orders, on each of them
#   tools/shards.sh checks      seats and orders by state, seats sold twice, the first and the last sale, on each
#   tools/shards.sh time [n]    what each spent its time on (tools/db-time.sh)
#   tools/shards.sh cpu         how much CPU each machine has used, and how often it was held back at its limit
set -euo pipefail
cd "$(dirname "$0")/.."
what="${1:-databases}"
urls="$(grep -E '^SHARD_URLS=' .env 2> /dev/null | cut -d= -f2- || true)"
if [ -n "$urls" ]; then
  dbs="$(echo "$urls" | tr ',' '\n' | sed -E 's|.*@([^/:]+).*|\1|' | tr '\n' ' ')"
else
  dbs="db"
fi
q() { docker compose exec -T "$1" psql -U tickets -d tickets -X -At -c "$2"; }
case "$what" in
  databases) echo "$dbs" ;;
  reset)
    for d in $dbs; do DB_SERVICE="$d" tools/reset.sh > /dev/null; q "$d" "SELECT pg_stat_statements_reset() IS NOT NULL" > /dev/null; done
    echo "reset: every seat is free and there are no orders on: $dbs" ;;
  checks)
    for d in $dbs; do
      echo "$d: $(q "$d" "SELECT 'events ' || (SELECT string_agg(DISTINCT event_id::text, ', ') FROM seats) || '; seats sold ' || (SELECT count(*) FROM seats WHERE status = 'sold') || ', held ' || (SELECT count(*) FROM seats WHERE status = 'held') || '; orders paid ' || count(*) FILTER (WHERE status = 'paid') || ', pending ' || count(*) FILTER (WHERE status = 'pending') || ', failed ' || count(*) FILTER (WHERE status = 'failed') || '; seats sold twice ' || (SELECT count(*) FROM (SELECT 1 FROM orders WHERE status = 'paid' GROUP BY event_id, seat_id HAVING count(*) > 1) t) || '; first sale ' || coalesce(min(paid_at)::time(1)::text, '-') || ', last ' || coalesce(max(paid_at)::time(1)::text, '-') FROM orders")"
    done
    echo "the card stand-in:  $(tools/standin.sh payments GET /stats)"
    echo "the email stand-in: $(tools/standin.sh mail GET /stats)" ;;
  time)
    for d in $dbs; do echo "== $d"; tools/db-time.sh "$d" "${2:-5}"; done ;;
  cpu)
    for d in $dbs; do
      docker compose exec -T "$d" cat /sys/fs/cgroup/cpu.stat /sys/fs/cgroup/cpu.max | awk -v d="$d" '
        $1 == "usage_usec" {u = $2} $1 == "nr_periods" {p = $2} $1 == "nr_throttled" {t = $2} $1 == "throttled_usec" {s = $2}
        NF == 2 && $2 == "100000" {q = ($1 == "max") ? "no limit" : sprintf("%.2f CPU", $1 / $2)}
        END {printf "%s: its machine is %s; CPU used so far %.1f s; held back at that limit in %d of %d tenths of a second, %.1f s in all\n", d, q, u / 1e6, t, p, s / 1e6}'
    done ;;
  *) echo "usage: shards.sh <databases|reset|checks|time|cpu>" >&2; exit 2 ;;
esac
