#!/bin/bash
# For a shard only. SHARD is this database's number, 0 to SHARDS - 1 (4). The main database has no SHARD, and
# this file does nothing there.
# A shard keeps the seats of its own events and no others, and gives its orders numbers that no other shard
# gives: with four shards, shard 0 counts 1, 5, 9 ..., shard 1 counts 2, 6, 10 ... So an order's number alone
# says which shard has it. It also has the index that step 7 added to the main database.
[ -n "${SHARD:-}" ] || exit 0
n="${SHARDS:-4}"
psql -v ON_ERROR_STOP=1 -q -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<SQL
DELETE FROM seats WHERE event_id % $n <> $SHARD;
VACUUM FULL seats;
ANALYZE seats;
ALTER TABLE orders ALTER COLUMN id SET START WITH $(( SHARD + 1 )) SET INCREMENT BY $n RESTART;
CREATE INDEX orders_by_buyer ON orders (email, event_id);
SQL
echo "shard $SHARD of $n: $(psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "SELECT count(*) || ' seats of the events ' || string_agg(DISTINCT event_id::text, ', ') FROM seats")"
