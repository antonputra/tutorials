"""The support agent's tools. Each one is a part of the platform the viewer has already met.

    find_orders      reads a buyer's orders on the STANDBY, as the read-only role support_agent; never the main database
    resend_ticket    puts a "send the ticket again" job on the QUEUE; the worker takes it and the email company sends it
    refund_order     asks the CARD COMPANY for a refund, with a key that makes a repeat safe. The agent pauses before
                     this tool runs: it runs only after a person approves (interrupt_on, in support.py)
    search_help      searches the help articles by meaning: the question's vector, from Ollama, in QDRANT
    ask_fraud_team   asks the fraud team's agent over A2A: "is this buyer part of a ring?"

tool() reads each function's name, type hints and docstring and builds the description the model is shown.
"""
import asyncio
import json
import os
import time

import httpx
import psycopg
from langchain.tools import tool
from psycopg.rows import dict_row

ORDERS_URL = os.environ.get("ORDERS_URL", "postgresql://support_agent@ag-db-standby/tickets")
PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "http://ag-payments:9000")
REFUND_TIMEOUT = float(os.environ.get("REFUND_TIMEOUT", "2"))
QDRANT_URL = os.environ.get("QDRANT_URL", "http://ag-qdrant:6333")
EMBEDDING_URL = os.environ.get("EMBEDDING_URL", "http://ag-ollama:11434")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "nomic-embed-text")
COLLECTION = "help"


def refund_key_on() -> bool:
    return os.environ.get("REFUND_KEY", "on") == "on"


def orders_of(email: str) -> list[dict]:
    with psycopg.connect(ORDERS_URL, row_factory=dict_row, application_name="support-agent") as db:
        return db.execute(
            "SELECT o.id, o.event_id AS event, e.name AS event_name, o.seat_id AS seat, o.status, o.charge_id,"
            " e.price_cents AS amount_cents, o.created_at, o.paid_at, o.card, o.device, o.addr"
            " FROM orders o JOIN events e ON e.id = o.event_id WHERE o.email = %s ORDER BY o.id", (email,)).fetchall()


def one_order(order_id: int) -> dict | None:
    with psycopg.connect(ORDERS_URL, row_factory=dict_row, application_name="support-agent") as db:
        return db.execute("SELECT o.id, o.email, o.status, o.charge_id, e.price_cents AS amount_cents"
                          " FROM orders o JOIN events e ON e.id = o.event_id WHERE o.id = %s", (order_id,)).fetchone()


@tool
def find_orders(email: str) -> str:
    """Find every order made with this email address: the event, the seat, the status (paid, failed or pending),
    the amount, when it was paid, and the card, device and address tokens of the purchase."""
    orders = orders_of(email)
    return json.dumps({"email": email, "orders": orders}, default=str)


@tool
def resend_ticket(order_id: int, email: str) -> str:
    """Send the ticket of a paid order again, to the email address on the order. Give the order's number and the
    buyer's email address; the order must belong to that address."""
    order = one_order(order_id)
    if order is None or order["email"] != email or order["status"] != "paid":
        return json.dumps({"queued": False, "order_id": order_id, "why": "no paid order with this number for this email"})
    import aio_pika

    async def publish():
        connection = await aio_pika.connect_robust(os.environ["QUEUE_URL"])
        async with connection:
            channel = await connection.channel()
            await channel.declare_queue("tickets", durable=True)
            await channel.default_exchange.publish(
                aio_pika.Message(json.dumps({"order": order_id}).encode(), delivery_mode=aio_pika.DeliveryMode.PERSISTENT),
                routing_key="tickets")

    asyncio.run(publish())
    return json.dumps({"queued": True, "order_id": order_id, "queue": "tickets"})


def pay_refund(order_id: int, amount_cents: int, log=print) -> dict:
    """The card company's refund call, with one retry after a timeout. With REFUND_KEY=on both tries carry one key."""
    order = one_order(order_id)
    if order is None:
        return {"refunded": False, "order_id": order_id, "why": "no such order"}
    headers = {"Idempotency-Key": f"refund-order-{order_id}"} if refund_key_on() else {}
    body = {"order": order_id, "charge": order["charge_id"], "amount_cents": amount_cents}
    for attempt in (1, 2):
        started = time.monotonic()
        try:
            reply = httpx.post(f"{PAYMENTS_URL}/refunds", json=body, headers=headers, timeout=REFUND_TIMEOUT)
            reply.raise_for_status()
            log(f"refund_order: try {attempt} for order {order_id}: the card company answered in "
                f"{time.monotonic() - started:.2f} s: {reply.text}")
            return {"refunded": True, "order_id": order_id, "amount_cents": amount_cents, "tries": attempt,
                    "key": headers.get("Idempotency-Key"), "card_company": reply.json()}
        except httpx.TimeoutException:
            log(f"refund_order: try {attempt} for order {order_id}: no answer from the card company in "
                f"{REFUND_TIMEOUT:.1f} s" + (", trying again" if attempt == 1 else ", giving up"))
    return {"refunded": False, "order_id": order_id, "why": "the card company did not answer, twice"}


@tool
def refund_order(order_id: int, amount_cents: int, reason: str) -> str:
    """Pay back an order to the buyer's card. Give the order's number, the amount in cents and the reason.
    A person approves every refund before it is paid."""
    return json.dumps(pay_refund(order_id, amount_cents))


def embed(texts: list[str]) -> list[list[float]]:
    reply = httpx.post(f"{EMBEDDING_URL}/api/embed", json={"model": EMBEDDING_MODEL, "input": texts}, timeout=120)
    reply.raise_for_status()
    return reply.json()["embeddings"]


def search_by_meaning(question: str, limit: int = 3) -> list[dict]:
    # nomic-embed-text wants these words in front: search_query for a question, search_document for a stored text.
    vector = embed([f"search_query: {question}"])[0]
    reply = httpx.post(f"{QDRANT_URL}/collections/{COLLECTION}/points/query",
                       json={"query": vector, "limit": limit, "with_payload": True}, timeout=30)
    reply.raise_for_status()
    return [{"id": p["id"], "title": p["payload"]["title"], "score": round(p["score"], 4), "body": p["payload"]["body"]}
            for p in reply.json()["result"]["points"]]


@tool
def search_help(question: str) -> str:
    """Search the help articles for this question. Returns the three closest articles, each with a score."""
    return json.dumps({"question": question, "results": search_by_meaning(question)})


def ask_fraud(email: str, card: str, device: str, addr: str) -> dict:
    """Ask the fraud team's agent over A2A, with the protocol's own library. Send, then follow the task to its end."""
    from a2a.client import ClientConfig, ClientFactory
    from a2a.helpers import get_artifact_text, new_text_message
    from a2a.types import GetTaskRequest, Role, SendMessageConfiguration, SendMessageRequest, TaskState

    question = f"Is this buyer part of a ring? email: {email}, card: {card}, device: {device}, addr: {addr}"

    async def call() -> dict:
        client = await ClientFactory(ClientConfig(streaming=False)).create_from_url(os.environ["FRAUD_AGENT_URL"])
        try:
            started, seen = time.monotonic(), []
            request = SendMessageRequest(message=new_text_message(question, role=Role.ROLE_USER),
                                         configuration=SendMessageConfiguration(return_immediately=True))
            task = None
            async for event in client.send_message(request):
                task = event.task
            seen.append(TaskState.Name(task.status.state))
            while task.status.state in (TaskState.TASK_STATE_SUBMITTED, TaskState.TASK_STATE_WORKING):
                if time.monotonic() - started > 60:
                    break
                await asyncio.sleep(0.05)
                task = await client.get_task(GetTaskRequest(id=task.id))
                if seen[-1] != TaskState.Name(task.status.state):
                    seen.append(TaskState.Name(task.status.state))
            return {"task_id": task.id, "states_seen": seen, "seconds": round(time.monotonic() - started, 3),
                    "answer": "\n".join(get_artifact_text(a) for a in task.artifacts)}
        finally:
            await client.close()

    return asyncio.run(call())


@tool
def ask_fraud_team(email: str, card: str, device: str, addr: str) -> str:
    """Ask the fraud team's agent whether a buyer is part of a ring of accounts. Give the buyer's email and the
    card, device and address tokens of their latest order. The answer starts with RING or NO RING."""
    return json.dumps(ask_fraud(email, card, device, addr))


SUPPORT_TOOLS = [find_orders, resend_ticket, refund_order, search_help, ask_fraud_team]
# FRAUD_TOOL=off: a support agent with no fraud team to ask (stage7b, 870s): the tool is not on offer at all.
if os.environ.get("FRAUD_TOOL", "on") == "off":
    SUPPORT_TOOLS = [t for t in SUPPORT_TOOLS if t is not ask_fraud_team]
