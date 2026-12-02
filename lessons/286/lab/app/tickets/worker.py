"""A worker: takes one ticket job at a time off the queue, makes the PDF and emails it.

Run it with: python -m tickets.worker
"""
import asyncio
import json
import signal

import aio_pika
import httpx

from . import config, store, ticket

if config.TELEMETRY == "on":
    from opentelemetry import trace

    from . import telemetry


async def main() -> None:
    if config.TELEMETRY == "on":
        telemetry.start_tracing("tickets-worker")
    await store.start()
    http = httpx.AsyncClient()
    connection = await aio_pika.connect_robust(config.QUEUE_URL)
    channel = await connection.channel()
    await channel.set_qos(prefetch_count=1)          # one job at a time
    queue = await channel.declare_queue("tickets", durable=True)
    done = 0

    async def handle(message: aio_pika.abc.AbstractIncomingMessage) -> None:
        nonlocal done
        order_id = json.loads(message.body)["order"]
        if await store.order(order_id) is None:       # a job that can never be done is not tried forever
            print(f"{config.COPY}: order {order_id} does not exist, the job is dropped", flush=True)
            await message.ack()
            return
        try:
            if config.TELEMETRY == "on":
                with trace.get_tracer("tickets").start_as_current_span(
                    "ticket job: make the PDF and email it", context=telemetry.pick_up(message.headers)
                ):
                    await ticket.send(http, order_id)
            else:
                await ticket.send(http, order_id)
        except Exception as error:                    # the email service did not take it
            print(f"{config.COPY}: order {order_id}: {type(error).__name__}, back on the queue", flush=True)
            await asyncio.sleep(1)
            await message.nack(requeue=True)          # not done: the queue gives the job out again
        else:
            await message.ack()                       # done: the queue forgets the job
            done += 1
            if done % 100 == 0:
                print(f"{config.COPY}: {done} tickets sent", flush=True)

    await queue.consume(handle)
    print(f"{config.COPY}: waiting for ticket jobs", flush=True)
    stop = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)
    await stop.wait()
    print(f"{config.COPY}: stopping after {done} tickets", flush=True)
    await connection.close()
    await http.aclose()
    await store.stop()


if __name__ == "__main__":
    asyncio.run(main())
