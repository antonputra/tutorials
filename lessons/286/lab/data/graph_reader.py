"""Stage 6: one more reader of the event log. It takes each sale from the topic `sales` and adds it to the graph.

  python /data/graph_reader.py [--servers s6-log:9092] [--group graph] [--file sales.jsonl] [--seconds 60]

A sale in the topic is one JSON record, written by the app (feeds.announce_sale):
  {"order": 1, "event": 3, "seat": 114, "email": "...", "amount_cents": 8900, "card": "...", "device": "...", "addr": "..."}
card, device and addr may be missing or null. For each sale the reader adds, in one transaction:
  the buyer (found by email, or made), the order, the BOUGHT relationship, and a USES relationship to each token,
  the card, device or address being found by its token, or made.
With --file it reads the same records from a file, one per line, instead of the topic.
"""
import argparse
import asyncio
import json
import os
import time

from neo4j import GraphDatabase

ap = argparse.ArgumentParser()
ap.add_argument("--servers", default="s6-log:9092")
ap.add_argument("--group", default="graph")
ap.add_argument("--file")
ap.add_argument("--seconds", type=float, default=60)
args = ap.parse_args()

graph = GraphDatabase.driver(os.environ["GRAPH_URL"], auth=None)
graph.execute_query("CREATE INDEX buyer_email IF NOT EXISTS FOR (b:Buyer) ON (b.email)")
graph.execute_query("CREATE INDEX thing_token IF NOT EXISTS FOR (t:Thing) ON (t.token)")
graph.execute_query("CALL db.awaitIndexes(300)")

ADD = """
MERGE (b:Buyer {email: $email})
  ON CREATE SET b.buyer = 'web:' + $email, b.first_seen = datetime()
MERGE (o:Order {order: 'live:' + toString($order)})
  ON CREATE SET o.event = $event, o.seat = $seat, o.cents = $amount_cents, o.at = datetime()
MERGE (b)-[:BOUGHT]->(o)
WITH b
UNWIND $tokens AS tok
MERGE (t:Thing {token: tok.token})
  ON CREATE SET t.kind = tok.kind, t.first_seen = datetime()
MERGE (b)-[u:USES]->(t)
RETURN count(u) AS uses
"""
LABEL = {"card": "Card", "device": "Device", "addr": "Address"}


def add(sale: dict, offset: str, written_ms: int | None) -> None:
    tokens = [{"kind": k, "token": sale[k]} for k in ("card", "device", "addr") if sale.get(k)]
    t = time.time()
    graph.execute_query(ADD, sale | {"tokens": tokens})
    for tok in tokens:      # give a new thing its label too (a label cannot be a parameter in MERGE)
        graph.execute_query(f"MATCH (t:Thing {{token: $token}}) SET t:{LABEL[tok['kind']]}", token=tok["token"])
    late = f", {(t - written_ms / 1000) * 1000:.0f} ms after the app wrote it" if written_ms else ""
    print(f"{time.strftime('%H:%M:%S')}  {offset}: order {sale['order']} by {sale['email']} "
          f"with {', '.join(x['token'] for x in tokens) or 'no tokens'}: added in {(time.time() - t) * 1000:.0f} ms{late}",
          flush=True)


async def from_topic() -> None:
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer("sales", bootstrap_servers=args.servers, group_id=args.group,
                                auto_offset_reset="earliest", enable_auto_commit=True)
    await consumer.start()
    print(f"{time.strftime('%H:%M:%S')}  reading the log 'sales' at {args.servers} as group '{args.group}'", flush=True)
    end = time.time() + args.seconds
    n = 0
    try:
        while time.time() < end:
            batch = await consumer.getmany(timeout_ms=500)
            for tp, records in batch.items():
                for r in records:
                    add(json.loads(r.value), f"sales:{tp.partition}:{r.offset}", r.timestamp)
                    n += 1
    finally:
        await consumer.stop()
    print(f"{time.strftime('%H:%M:%S')}  stopped after {args.seconds:.0f} s: {n} sales added to the graph", flush=True)


if args.file:
    for i, line in enumerate(open(args.file)):
        if line.strip():
            add(json.loads(line), f"{os.path.basename(args.file)}:{i + 1}", None)
else:
    asyncio.run(from_topic())
graph.close()
