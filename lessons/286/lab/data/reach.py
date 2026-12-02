"""Stage 6: "which buyers are connected to this one within N steps?", on PostgreSQL and on Neo4j.

  docker compose -f compose.data.yaml run --rm s6-tools python /data/reach.py [--starts ring_12800,honest]
        [--steps 1,2,3,4,6,8,10] [--runs 3] [--cypher var|qpp] [--db both|pg|neo] [--limit 60]

One step is buyer -> a card, device or address -> another buyer who used it. The starting buyers come from
/data/import/start.csv (made by history.py). For each starting buyer and each N: one run to warm the caches, then
--runs timed runs; the time is the median, from the question sent to the last row read, measured in this client.
Both databases must give the same buyers: their sorted lists are compared, and a short hash of each is printed.
A question that takes longer than --limit seconds is stopped by the database itself, and the row says so.
"""
import argparse
import hashlib
import os
import statistics
import time

import psycopg
from neo4j import GraphDatabase, Query

ap = argparse.ArgumentParser()
ap.add_argument("--starts", default="ring_12800,ring_200,household,honest")
ap.add_argument("--steps", default="1,2,3,4,5,6,8,10")
ap.add_argument("--runs", type=int, default=3)
ap.add_argument("--cypher", default="var", choices=["var", "qpp"])
ap.add_argument("--db", default="both", choices=["both", "pg", "neo"])
ap.add_argument("--limit", type=float, default=60)
args = ap.parse_args()

PG = """
WITH RECURSIVE reach(buyer, depth) AS (
  SELECT %(start)s::int, 0
  UNION
  SELECT u2.buyer, r.depth + 1
  FROM reach r
  JOIN uses u1 ON u1.buyer = r.buyer
  JOIN uses u2 ON u2.thing = u1.thing AND u2.buyer <> r.buyer
  WHERE r.depth < %(n)s
)
SELECT buyer FROM reach WHERE buyer <> %(start)s GROUP BY buyer ORDER BY buyer
"""

CYPHER = {
    # A step is two relationships (buyer -> thing <- buyer), so N steps are up to 2N relationships.
    "var": "MATCH (b:Buyer {buyer: $start})-[:USES*1..%d]-(o:Buyer) WHERE o <> b "
           "RETURN DISTINCT o.buyer AS buyer ORDER BY buyer",
    "qpp": "MATCH (b:Buyer {buyer: $start})((:Buyer)-[:USES]->(:Thing)<-[:USES]-(:Buyer)){1,%d}(o:Buyer) WHERE o <> b "
           "RETURN DISTINCT o.buyer AS buyer ORDER BY buyer",
}

starts = dict(line.strip().split(",") for line in open("/data/import/start.csv"))
pg = psycopg.connect(os.environ["HISTORY_URL"], autocommit=True)
pg.execute(f"SET statement_timeout = '{int(args.limit * 1000)}ms'")
neo = GraphDatabase.driver(os.environ["GRAPH_URL"], auth=None)


def ask_pg(start: int, n: int):
    t = time.perf_counter()
    try:
        rows = [r[0] for r in pg.execute(PG, {"start": start, "n": n}).fetchall()]
    except psycopg.errors.QueryCanceled:
        return None, time.perf_counter() - t
    return rows, time.perf_counter() - t


def ask_neo(start: int, n: int):
    text = CYPHER[args.cypher] % (n if args.cypher == "qpp" else 2 * n)
    t = time.perf_counter()
    try:
        with neo.session(database="neo4j") as s:
            # neo4j-admin import keeps an :ID column as a string property: the buyer's number is "999147" there.
            rows = sorted(int(r["buyer"]) for r in s.run(Query(text, timeout=args.limit), start=str(start)))
    except Exception as error:     # the database stops a transaction that outlives its timeout
        if "Timeout" in type(error).__name__ or "timeout" in str(error).lower() or "terminated" in str(error).lower():
            return None, time.perf_counter() - t
        raise
    return rows, time.perf_counter() - t


def timed(ask, start, n):
    rows, took = ask(start, n)                       # the warm-up run
    if rows is None:
        return None, [took]
    times = []
    for _ in range(args.runs):
        rows, took = ask(start, n)
        if rows is None:
            return None, [took]
        times.append(took)
    return rows, times


def short(rows):
    return hashlib.sha256(",".join(map(str, rows)).encode()).hexdigest()[:10]


print(f"PostgreSQL: {pg.execute('SHOW server_version').fetchone()[0]}; Neo4j: "
      f"{neo.execute_query('CALL dbms.components() YIELD versions RETURN versions[0] AS v').records[0]['v']}")
print(f"Cypher form: {args.cypher}: {CYPHER[args.cypher] % 0}".replace("..0", "..2N").replace("{1,0}", "{1,N}"))
print(f"each time: the median of {args.runs} runs after one warm-up run, in ms; stopped after {args.limit:.0f} s\n")
print(f"{'start':12} {'buyer':>7} {'N':>3}  {'Postgres buyers':>15} {'ms':>9}  {'Neo4j buyers':>12} {'ms':>9}  same")
for name in args.starts.split(","):
    start = int(starts[name])
    for n in [int(x) for x in args.steps.split(",")]:
        a = b = None
        cells = []
        if args.db in ("both", "pg"):
            a, ta = timed(ask_pg, start, n)
            cells.append(f"{len(a):>15,} {statistics.median(ta) * 1000:>9.1f}" if a is not None
                         else f"{'stopped':>15} {ta[0] * 1000:>9.0f}")
        else:
            cells.append(f"{'':>15} {'':>9}")
        if args.db in ("both", "neo"):
            b, tb = timed(ask_neo, start, n)
            cells.append(f"{len(b):>12,} {statistics.median(tb) * 1000:>9.1f}" if b is not None
                         else f"{'stopped':>12} {tb[0] * 1000:>9.0f}")
        else:
            cells.append(f"{'':>12} {'':>9}")
        same = ""
        if a is not None and b is not None:
            same = f"yes {short(a)}" if a == b else f"NO {short(a)} {short(b)}"
        elif a is not None:
            same = short(a)
        elif b is not None:
            same = short(b)
        print(f"{name:12} {start:>7} {n:>3}  {cells[0]}  {cells[1]}  {same}", flush=True)
neo.close()
pg.close()
