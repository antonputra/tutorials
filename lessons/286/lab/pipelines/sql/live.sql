-- Stage 5: ClickHouse as one more reader of the event log. A Kafka table reads the topic `sales` (its own group,
-- `warehouse`); a materialized view moves each batch it reads into an ordinary table, with the moment the app wrote
-- the sale (the record's timestamp) and the moment it arrived here.
CREATE TABLE IF NOT EXISTS warehouse.sales_from_log (
  `order`      UInt64,
  event        UInt32,
  seat         UInt32,
  email        String,
  amount_cents UInt32,
  card         Nullable(String),
  device       Nullable(String),
  addr         Nullable(String)
) ENGINE = Kafka
SETTINGS kafka_broker_list = 'p-log:9092', kafka_topic_list = 'sales', kafka_group_name = 'warehouse',
         kafka_format = 'JSONEachRow';

CREATE TABLE IF NOT EXISTS warehouse.sales_live (
  `order`      UInt64,
  event        UInt32,
  seat         UInt32,
  email        String,
  amount_cents UInt32,
  card         Nullable(String),
  device       Nullable(String),
  addr         Nullable(String),
  written_at   DateTime64(3, 'UTC'),
  arrived_at   DateTime64(3, 'UTC')
) ENGINE = MergeTree
ORDER BY written_at;

CREATE MATERIALIZED VIEW IF NOT EXISTS warehouse.sales_live_mv TO warehouse.sales_live AS
SELECT `order`, event, seat, email, amount_cents, card, device, addr,
       _timestamp_ms AS written_at, now64(3) AS arrived_at
FROM warehouse.sales_from_log;
