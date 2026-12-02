#!/bin/bash
# s5-row-change.sh update|lightweight-update|delete <order id> : one row changed or deleted in the warehouse
# (ClickHouse), with what it cost: the time, and what the table's parts went through, from ClickHouse's own logs.
#   update              ALTER TABLE … UPDATE, a "mutation" (mutations_sync = 1: the command waits until it is done)
#   lightweight-update  UPDATE … SET, the newer lightweight update
#   delete              DELETE FROM, the lightweight delete
set -uo pipefail
kind="$1"; id="$2"
q() { docker exec pipelines-p-warehouse-1 clickhouse-client --format PrettyCompactMonoBlock -q "$1" 2>&1; }
tq() { docker exec pipelines-p-warehouse-1 clickhouse-client --time -q "$1" 2>&1; }
echo "-- the order before:"
q "SELECT id, event_name, status, amount_cents, day, card FROM warehouse.orders WHERE id = $id"
echo "-- the table: parts and rows (active parts)"
q "SELECT count() AS parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS on_disk FROM system.parts WHERE database = 'warehouse' AND table = 'orders' AND active"
since=$(docker exec pipelines-p-warehouse-1 clickhouse-client -q "SELECT now64(3)")
echo "-- $(date '+%H:%M:%S') the change, timed by clickhouse-client --time (seconds, on the last line):"
case "$kind" in
  update) tq "ALTER TABLE warehouse.orders UPDATE status = 'refunded' WHERE id = $id SETTINGS mutations_sync = 1" ;;
  lightweight-update) tq "UPDATE warehouse.orders SET status = 'refunded' WHERE id = $id" ;;
  delete) tq "DELETE FROM warehouse.orders WHERE id = $id" ;;
esac
echo "-- the order after:"
q "SELECT id, event_name, status, amount_cents, day FROM warehouse.orders WHERE id = $id"
docker exec pipelines-p-warehouse-1 clickhouse-client -q "SYSTEM FLUSH LOGS" >/dev/null
echo "-- the mutations it made (system.mutations):"
q "SELECT mutation_id, command, create_time, parts_to_do, is_done, latest_fail_reason FROM system.mutations WHERE database = 'warehouse' AND table = 'orders' AND create_time >= toDateTime('$since') - 1 ORDER BY create_time"
echo "-- what the table's parts went through since the change (system.part_log):"
q "SELECT event_type, count() AS parts, sum(rows) AS rows_in_them, formatReadableSize(sum(size_in_bytes)) AS their_size, formatReadableSize(sum(bytes_uncompressed)) AS uncompressed, max(duration_ms) AS longest_ms FROM system.part_log WHERE database = 'warehouse' AND table = 'orders' AND event_time_microseconds >= '$since' GROUP BY event_type"
echo "-- the table after: parts and rows (active parts)"
q "SELECT count() AS parts, sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS on_disk FROM system.parts WHERE database = 'warehouse' AND table = 'orders' AND active"
q "SELECT count() AS rows_counted FROM warehouse.orders"
