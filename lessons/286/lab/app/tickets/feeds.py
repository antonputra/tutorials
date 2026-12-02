"""Where the app puts work for later: the job queue, and the event log."""
import json

import aio_pika

from . import config

_connection = None
_channel = None
_producer = None


async def start() -> None:
    global _connection, _channel, _producer
    if config.TICKETS == "queue" or config.SALES_FEED == "queue":
        _connection = await aio_pika.connect_robust(config.QUEUE_URL)
        _channel = await _connection.channel()
        await _channel.declare_queue("tickets", durable=True)
        await _channel.declare_queue("sales", durable=True)
    if config.SALES_FEED == "log":
        from aiokafka import AIOKafkaProducer

        _producer = AIOKafkaProducer(bootstrap_servers=config.LOG_SERVERS)
        await _producer.start()


async def stop() -> None:
    if _producer:
        await _producer.stop()
    if _connection:
        await _connection.close()


async def _to_queue(queue: str, body: dict) -> None:
    headers = {}
    if config.TELEMETRY == "on":      # the job carries the trace's id, so the worker's part joins the same trace
        from . import telemetry

        headers = telemetry.carry()
    await _channel.default_exchange.publish(
        aio_pika.Message(
            json.dumps(body).encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT, headers=headers
        ),
        routing_key=queue,
    )


async def queue_ticket(order_id: int) -> None:
    """A job: make and send the ticket of this order. A worker takes it off the queue."""
    await _to_queue("tickets", {"order": order_id})


async def announce_sale(sale: dict) -> None:
    """A fact: this ticket was sold. On a queue one reader takes it. In the log it stays for every reader."""
    if config.SALES_FEED == "queue":
        await _to_queue("sales", sale)
    elif config.SALES_FEED == "log":
        await _producer.send_and_wait("sales", json.dumps(sale).encode())
