-- Stage 6: where PostgreSQL's time goes in "within N steps", for the member of the biggest ring (buyer 999147).
-- psql -v n=30 -f /data/reach-explain.sql
\echo 'the rows the recursion makes at each depth, against the buyers that are new at that depth (N = ' :n '):'
WITH RECURSIVE reach(buyer, depth) AS (
  SELECT 999147, 0
  UNION
  SELECT u2.buyer, r.depth + 1
  FROM reach r JOIN uses u1 ON u1.buyer = r.buyer JOIN uses u2 ON u2.thing = u1.thing AND u2.buyer <> r.buyer
  WHERE r.depth < :n
), firsts AS (SELECT buyer, min(depth) AS first FROM reach GROUP BY buyer)
SELECT r.depth, count(*) AS rows_made, count(*) FILTER (WHERE r.depth = f.first) AS buyers_new_here
FROM reach r JOIN firsts f USING (buyer) GROUP BY r.depth ORDER BY r.depth;
\echo 'the plan, run, with its own counts (EXPLAIN ANALYZE):'
EXPLAIN (ANALYZE, BUFFERS, COSTS OFF)
WITH RECURSIVE reach(buyer, depth) AS (
  SELECT 999147, 0
  UNION
  SELECT u2.buyer, r.depth + 1
  FROM reach r JOIN uses u1 ON u1.buyer = r.buyer JOIN uses u2 ON u2.thing = u1.thing AND u2.buyer <> r.buyer
  WHERE r.depth < :n
)
SELECT buyer FROM reach WHERE buyer <> 999147 GROUP BY buyer ORDER BY buyer;
