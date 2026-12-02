"""Stage 7's trap 1: one count of the ring's buyers, asked three ways, read-only on stage 6's graph.

    python -m desk.count_trap CARD DEVICE ADDR      (run in ag-fraud, the one container on the graph's network)
"""
import sys

from neo4j import READ_ACCESS

from desk.fraud_service import REACH, STEPS, WHO_USES, graph

tokens = sys.argv[1:4]
with graph.session(database="neo4j", default_access_mode=READ_ACCESS) as s:
    buyers = sorted({r["buyer"] for r in s.run(WHO_USES, tokens=tokens)})
    print(f"tokens {tokens}: known buyers {buyers}; {STEPS} steps = up to {2 * STEPS} relationships\n")
    head = REACH.split("RETURN")[0] % (2 * STEPS)
    for ret in ("count(DISTINCT o) AS n",
                "count(DISTINCT o.buyer) AS n",
                "count(DISTINCT elementId(o)) AS n",
                "count(DISTINCT o) AS a, count(DISTINCT o.buyer) AS b, count(DISTINCT elementId(o)) AS c",
                "collect(DISTINCT o.buyer) AS list"):
        for attempt in (1, 2):
            row = s.run(head + "RETURN " + ret, buyers=buyers).single()
            shown = {k: (len(v) if isinstance(v, list) else v) for k, v in dict(row).items()}
            print(f"RETURN {ret:<90} try {attempt}: {shown}" + ("   (length of the list)" if "list" in shown else ""))
