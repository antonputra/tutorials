"""Stage 6: who is connected to this buyer, found by email, within N steps; and which of them are in a known ring.

  python /data/live_check.py <email> [--steps 1,2,4,12]
The rings are known only to the script that made the history (/data/import/rings.csv); the graph does not hold them.
"""
import argparse
import collections
import os

from neo4j import GraphDatabase

ap = argparse.ArgumentParser()
ap.add_argument("email")
ap.add_argument("--steps", default="1,2,4,12")
args = ap.parse_args()
ring_of = {}
for line in open("/data/import/rings.csv"):
    size, b = line.strip().split(",")
    ring_of[b] = int(size)
g = GraphDatabase.driver(os.environ["GRAPH_URL"], auth=None)
me = g.execute_query("MATCH (b:Buyer {email: $e}) OPTIONAL MATCH (b)-[:USES]->(t) RETURN b.buyer AS id, "
                     "collect(t.token) AS tokens", e=args.email).records
if not me:
    print(f"{args.email}: not in the graph")
else:
    print(f"{args.email}: in the graph as {me[0]['id']}, uses {', '.join(sorted(me[0]['tokens']))}")
    for n in [int(x) for x in args.steps.split(",")]:
        rows = g.execute_query(f"MATCH (b:Buyer {{email: $e}})-[:USES*1..{2 * n}]-(o:Buyer) WHERE o <> b "
                               "RETURN DISTINCT o.buyer AS id", e=args.email).records
        rings = collections.Counter(ring_of.get(r["id"]) for r in rows)
        parts = ", ".join(f"{c} of the ring of {s:,}" for s, c in sorted(rings.items(), key=lambda x: x[0] or 0) if s)
        print(f"  within {n:>2} steps: {len(rows):,} buyers" + (f" ({parts}; {rings.get(None, 0)} in no ring)" if rows else ""))
g.close()
