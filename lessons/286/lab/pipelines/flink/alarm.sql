-- Stage 5, chapter 19: the card alarm, a Flink SQL job over the event log.
-- For every sale, Flink counts that card's tickets (and its accounts) over the minute before it, by the moment the
-- app wrote the sale (the record's timestamp in Kafka). More than four tickets on one card in a minute: an alarm,
-- written to the topic `alarms`. Flink keeps those counts as state, and saves it with the Kafka offsets at every
-- checkpoint (every 5 seconds here). Checkpoints are off unless a job turns them on (the sources, part 7).
SET 'execution.checkpointing.interval' = '${CHECKPOINTS}';
SET 'pipeline.name' = 'card-alarm';

CREATE TABLE sales (
  `order`      BIGINT,
  event        INT,
  seat         INT,
  email        STRING,
  amount_cents INT,
  card         STRING,
  device       STRING,
  addr         STRING,
  written_at   TIMESTAMP_LTZ(3) METADATA FROM 'timestamp',
  WATERMARK FOR written_at AS written_at - INTERVAL '1' SECOND
) WITH (
  'connector' = 'kafka',
  'topic' = 'sales',
  'properties.bootstrap.servers' = 'p-log:9092',
  'properties.group.id' = 'flink-card-alarm',
  'scan.startup.mode' = 'latest-offset',
  'format' = 'json'
);

CREATE TABLE alarms (
  card        STRING,
  tickets     BIGINT,
  accounts    BIGINT,
  last_order  BIGINT,
  bought_at   TIMESTAMP_LTZ(3),
  raised_at   TIMESTAMP_LTZ(3)
) WITH (
  'connector' = 'kafka',
  'topic' = 'alarms',
  'properties.bootstrap.servers' = 'p-log:9092',
  'format' = 'json'
);

INSERT INTO alarms
SELECT card, tickets, accounts, `order`, written_at, CURRENT_TIMESTAMP
FROM (
  SELECT card, `order`, written_at,
         COUNT(*) OVER last_minute AS tickets,
         COUNT(DISTINCT email) OVER last_minute AS accounts
  FROM sales
  WHERE card IS NOT NULL
  WINDOW last_minute AS (PARTITION BY card ORDER BY written_at
                         RANGE BETWEEN INTERVAL '1' MINUTE PRECEDING AND CURRENT ROW)
)
WHERE tickets > 4;
