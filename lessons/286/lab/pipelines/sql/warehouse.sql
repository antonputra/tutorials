-- Stage 5's warehouse in ClickHouse: the orders as the nightly job loads them, one line per card and day,
-- and the sales as they arrive from the event log.
CREATE DATABASE IF NOT EXISTS warehouse;

-- Every order, with what the transform adds: the event's name and venue, the price paid, the New York day.
CREATE TABLE IF NOT EXISTS warehouse.orders (
  id           UInt64,
  event_id     UInt32,
  event_name   LowCardinality(String),
  venue        LowCardinality(String),
  seat_id      UInt32,
  email        String,
  status       LowCardinality(String),
  amount_cents UInt32,
  created_at   DateTime64(3, 'UTC'),
  paid_at      Nullable(DateTime64(3, 'UTC')),
  day          Date,
  card         Nullable(String),
  device       Nullable(String),
  addr         Nullable(String),
  shard        UInt8
) ENGINE = MergeTree
PARTITION BY toYYYYMM(day)
ORDER BY (day, event_id, id);

-- The nightly check's question: each card's tickets, accounts and events, per day.
CREATE TABLE IF NOT EXISTS warehouse.cards_daily (
  day      Date,
  card     String,
  tickets  UInt32,
  accounts UInt32,
  events   UInt32,
  first_at DateTime64(3, 'UTC'),
  last_at  DateTime64(3, 'UTC')
) ENGINE = MergeTree
ORDER BY (day, card);
