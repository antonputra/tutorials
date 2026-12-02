"""A reader of sales: the promoter's report, or the fraud check. Each one counts the sales it hears about.

Run it with: python -m tickets.reader report        (SALES_FEED=queue or log decides where it listens)
"""
import asyncio
import json
import signal
import sys

from . import config


async def main(name: str) -> None:
    seen = 0
    cents = 0
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)

    def count(body: bytes) -> None:
        nonlocal seen, cents
        seen += 1
        cents += json.loads(body)["amount_cents"]

    async def say() -> None:
        last = -1
        while True:
            await asyncio.sleep(1)
            if seen != last:
                last = seen
                print(f"{name}: {seen:,} sales, ${cents / 100:,.2f}", flush=True)

    teller = asyncio.create_task(say())
    if config.SALES_FEED == "log":
        from aiokafka import AIOKafkaConsumer

        # A group of its own: this reader keeps its own place in the log, and starts at the first record.
        consumer = AIOKafkaConsumer(
            "sales", bootstrap_servers=config.LOG_SERVERS, group_id=name, auto_offset_reset="earliest"
        )
        await consumer.start()
        print(f"{name}: reading the log 'sales' as group '{name}'", flush=True)

        async def read() -> None:
            async for record in consumer:
                count(record.value)

        task = asyncio.create_task(read())
        await stop.wait()
        task.cancel()
        await consumer.stop()
    else:
        import aio_pika

        connection = await aio_pika.connect_robust(config.QUEUE_URL)
        channel = await connection.channel()
        queue = await channel.declare_queue("sales", durable=True)

        async def handle(message: aio_pika.abc.AbstractIncomingMessage) -> None:
            count(message.body)
            await message.ack()

        await queue.consume(handle)
        print(f"{name}: reading the queue 'sales'", flush=True)
        await stop.wait()
        await connection.close()
    teller.cancel()
    print(f"{name}: final count {seen:,} sales, ${cents / 100:,.2f}", flush=True)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "report"))
