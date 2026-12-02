#!/bin/bash
# The warehouse's first fill, once: every shard's orders before a day (New York time), read by ClickHouse itself
# from each shard with its postgresql() table function, with the same columns the nightly transform makes.
# From then on the nightly job adds each day. Run in p-warehouse:  bash /sql/backfill.sh 2026-11-21
#
# The trap (capture 603): postgresql() read a `timestamptz` as the clock time the shard printed in its own time zone
# (New York) and took it for UTC, so every time came out five hours early. Each shard gets a view, orders_utc
# (sql/orders_utc.sql), that hands over the times as UTC clock times (`timestamp` without a zone), which ClickHouse
# reads as UTC.
#
# A second trap (capture 603b): a time written with a zone, toDateTime64('… 00:00:00', 3, 'America/New_York'), lost
# its zone when ClickHouse passed the filter on to PostgreSQL, so the first fill stopped at midnight UTC, five hours
# early. The limit is now given as a UTC clock time, the same kind as the view's.
set -eu
until="$1"
cut=$(clickhouse-client --query "SELECT toString(toTimeZone(toDateTime64('$until 00:00:00', 3, 'America/New_York'), 'UTC'))")
echo "every order before $until 00:00 in New York, which is $cut UTC"
for n in 0 1 2 3; do
  s=$(date +%s)
  clickhouse-client --query "
    INSERT INTO warehouse.orders
    SELECT o.id, o.event_id, e.name, e.venue, o.seat_id, o.email, o.status, e.price_cents,
           o.created_at, o.paid_at, toDate(o.created_at, 'America/New_York'), o.card, o.device, o.addr, $n
    FROM postgresql('p-shard$n:5432', 'tickets', 'orders_utc', 'tickets', '') AS o
    INNER JOIN postgresql('p-shard$n:5432', 'tickets', 'events', 'tickets', '') AS e ON e.id = o.event_id
    WHERE o.created_at < toDateTime64('$cut', 3)"
  echo "shard $n: $(clickhouse-client --query "SELECT count() FROM warehouse.orders WHERE shard = $n") rows, $(( $(date +%s) - s )) s"
done
