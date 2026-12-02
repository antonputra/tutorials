-- Stage 6: the history in PostgreSQL, in a database of its own ("history") on stage 6's copy of the database.
-- Run with: psql -U tickets -d history -f /data/history-postgres.sql   (the CSV files from history.py in /data/import)
\timing on
DROP TABLE IF EXISTS uses, orders, things, buyers;
CREATE TABLE buyers (id int PRIMARY KEY, email text NOT NULL);
CREATE TABLE things (id int PRIMARY KEY, kind text NOT NULL, token text NOT NULL);   -- card, device or addr
CREATE TABLE uses   (buyer int NOT NULL, thing int NOT NULL);                     -- a buyer used this card, device, address
CREATE TABLE orders (id bigint PRIMARY KEY, buyer int NOT NULL, at timestamptz NOT NULL, cents int NOT NULL);
COPY buyers FROM '/data/import/buyers.csv' (FORMAT csv);
COPY things (id, kind, token) FROM '/data/import/things.csv' (FORMAT csv);
COPY uses   FROM '/data/import/uses.csv' (FORMAT csv);
COPY orders FROM '/data/import/orders.csv' (FORMAT csv);
-- The indexes a careful engineer adds for "who shares a thing with this buyer": both directions of uses,
-- each with the other column in it, so that a step is an index-only scan.
ALTER TABLE uses ADD PRIMARY KEY (buyer, thing);
CREATE INDEX uses_by_thing ON uses (thing, buyer);
CREATE INDEX orders_by_buyer ON orders (buyer);
VACUUM ANALYZE buyers; VACUUM ANALYZE things; VACUUM ANALYZE uses; VACUUM ANALYZE orders;
\timing off
SELECT relname AS "table or index", pg_size_pretty(pg_relation_size(oid)) AS size
FROM pg_class WHERE relname IN ('buyers','things','uses','orders','uses_pkey','uses_by_thing','orders_by_buyer','buyers_pkey','things_pkey','orders_pkey')
ORDER BY relname;
SELECT pg_size_pretty(pg_database_size('history')) AS the_whole_database;
