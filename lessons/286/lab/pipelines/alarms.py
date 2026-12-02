"""Stage 5: print Flink's alarms as they arrive in the topic `alarms`, and how long after the purchase each came.

  python /pipelines/alarms.py [--seconds 120] [--from-start]

bought_at is the moment the app wrote the sale that crossed the limit (that record's timestamp in Kafka); the alarm's
own record timestamp is when Flink wrote the alarm. The delay is the second minus the first. Times are UTC.
"""
import argparse
import asyncio
import datetime as dt
import json
import time

from aiokafka import AIOKafkaConsumer

ap = argparse.ArgumentParser()
ap.add_argument("--seconds", type=float, default=120)
ap.add_argument("--from-start", action="store_true")
ap.add_argument("--servers", default="p-log:9092")
args = ap.parse_args()


def ms_text(ms: int) -> str:
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%H:%M:%S.%f")[:-3]


async def main() -> None:
    consumer = AIOKafkaConsumer("alarms", bootstrap_servers=args.servers, group_id=None,
                                auto_offset_reset="earliest" if args.from_start else "latest")
    await consumer.start()
    print(f"{time.strftime('%H:%M:%S')} UTC  watching the topic 'alarms' for {args.seconds:.0f} s", flush=True)
    end = time.time() + args.seconds
    n = 0
    try:
        while time.time() < end:
            batch = await consumer.getmany(timeout_ms=200)
            for _, records in batch.items():
                for r in records:
                    a = json.loads(r.value)
                    bought = dt.datetime.fromisoformat(a["bought_at"].replace("Z", "+00:00"))
                    bought_ms = int(bought.timestamp() * 1000)
                    n += 1
                    print(f"alarm {n:>3}  offset {r.offset:>4}  card {a['card']:<12} {a['tickets']} tickets, "
                          f"{a['accounts']} accounts in the minute up to order {a['last_order']}: "
                          f"bought {ms_text(bought_ms)}, alarm written {ms_text(r.timestamp)}, "
                          f"{(r.timestamp - bought_ms) / 1000:.2f} s later", flush=True)
    finally:
        await consumer.stop()
    print(f"{time.strftime('%H:%M:%S')} UTC  {n} alarms", flush=True)


asyncio.run(main())
