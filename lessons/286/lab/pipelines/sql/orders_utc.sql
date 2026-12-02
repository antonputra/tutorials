-- On each shard, for the warehouse's first fill (backfill.sh): the orders with their times as UTC clock times.
CREATE OR REPLACE VIEW orders_utc AS
SELECT id, event_id, seat_id, email, status,
       created_at AT TIME ZONE 'UTC' AS created_at, paid_at AT TIME ZONE 'UTC' AS paid_at, card, device, addr
FROM orders;
