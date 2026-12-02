"""The ticket seller's app. One running process is one copy of it."""
import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import config, store, ticket

if config.TELEMETRY == "on":
    from . import telemetry

    step = telemetry.step
else:
    from contextlib import nullcontext

    def step(name: str):
        return nullcontext()

# The cart in memory: what this copy remembers, and no other copy knows.
carts: dict[str, tuple[int, int, float]] = {}        # buyer -> (event, seat, until)
holds: dict[tuple[int, int], tuple[str, float]] = {}  # (event, seat) -> (buyer, until)

state = SimpleNamespace(http=None, cache=None, feeds=None)
refreshing: dict[int, asyncio.Lock] = {}              # one refresh of a seat map at a time, per copy


@asynccontextmanager
async def lifespan(app: FastAPI):
    await store.start()
    state.http = httpx.AsyncClient(timeout=5)
    if config.CACHE_URL:
        import redis.asyncio as redis

        # A request waits for a free connection to the cache; it does not fail when all are busy.
        state.cache = redis.Redis(
            connection_pool=redis.BlockingConnectionPool.from_url(
                config.CACHE_URL, decode_responses=True, max_connections=50, timeout=5
            )
        )
    if config.TICKETS == "queue" or config.SALES_FEED != "off":
        from . import feeds

        try:
            await feeds.start()
        except BaseException:
            # A copy that cannot reach the queue or the log must end, so that whatever runs it starts it again.
            # With its database connections left open it would stay alive and never answer.
            await state.http.aclose()
            await store.stop()
            raise
        state.feeds = feeds
    yield
    if state.feeds:
        await state.feeds.stop()
    if state.cache:
        await state.cache.aclose()
    await state.http.aclose()
    await store.stop()


app = FastAPI(title="tickets", lifespan=lifespan)

if config.TELEMETRY == "on":
    telemetry.setup(app)


# --- version 1.1: seats left, live ---
from . import live  # noqa: E402

app.include_router(live.router)
# --- end of version 1.1 ---


def problem(status: int, error: str) -> JSONResponse:
    return JSONResponse({"error": error}, status_code=status)


@app.middleware("http")
async def stamp(request: Request, call_next):
    """Every buyer gets a session cookie, and every answer says which copy made it."""
    request.state.sid = request.cookies.get("sid") or uuid.uuid4().hex
    response = await call_next(request)
    response.headers["X-Served-By"] = config.COPY
    if "sid" not in request.cookies:
        response.set_cookie("sid", request.state.sid, httponly=True, samesite="lax")
    return response


@app.get("/healthz")
async def healthz():
    return {"ok": True, "copy": config.COPY, "version": config.VERSION}


@app.get("/events/{event_id}")
async def get_event(event_id: int):
    ev = await store.event(event_id)
    if ev is None:
        return problem(404, "no_such_event")
    return {
        "id": ev["id"],
        "name": ev["name"],
        "venue": ev["venue"],
        "starts_at": ev["starts_at"].isoformat(),
        "price": f"${ev['price_cents'] / 100:.2f}",
        "seats": ev["seats"],
    }


@app.get("/events/{event_id}/seats")
async def get_seats(event_id: int, response: Response):
    """The seat map: one letter per seat. With a cache, most answers never reach the database."""
    key = f"seatmap:{event_id}"

    async def from_cache():
        hit = await state.cache.get(key)
        if not hit:
            return None
        data = json.loads(hit)
        data["age_seconds"] = round(time.time() - data.pop("read_at"), 1)
        response.headers["X-Cache"] = "HIT"
        return data

    if not state.cache:
        seats = await store.seat_map(event_id)
        if not seats:
            return problem(404, "no_such_event")
        return {"event": event_id, "free": seats.count("f"), "seats": seats, "age_seconds": 0.0}

    data = await from_cache()
    if data:
        return data
    # Not in the cache. One request of this copy reads the database; the others wait for its answer
    # and take it from the cache, so a slow database is not asked the same question a hundred times.
    async with refreshing.setdefault(event_id, asyncio.Lock()):
        data = await from_cache()
        if data:
            return data
        seats = await store.seat_map(event_id)
        if not seats:
            return problem(404, "no_such_event")
        data = {"event": event_id, "free": seats.count("f"), "seats": seats}
        await state.cache.set(key, json.dumps(data | {"read_at": time.time()}), ex=config.SEATMAP_TTL)
    response.headers["X-Cache"] = "MISS"
    data["age_seconds"] = 0.0
    return data


class Hold(BaseModel):
    seat: int


def cart_event(request: Request) -> int | None:
    """With shards: the event of the buyer's cart, from a cookie. It says which database has the cart."""
    value = request.cookies.get("cart", "")
    return int(value) if store.shards and value.isdigit() else None


@app.post("/events/{event_id}/hold")
async def hold(event_id: int, body: Hold, request: Request, response: Response):
    """Put one seat in the buyer's cart for two minutes."""
    sid = request.state.sid
    ev = await store.event(event_id)
    if ev is None or not 1 <= body.seat <= ev["seats"]:
        return problem(404, "no_such_seat")
    if config.CART_STORE == "db":
        if store.shards:
            before = cart_event(request)
            if before is not None and store.home(before) is not store.home(event_id):
                await store.let_go(sid, before)       # the old seat is on another database
            response.set_cookie("cart", str(event_id), httponly=True, samesite="lax")
        async with store.connection(store.home(event_id)) as conn:
            await store.release_others(conn, event_id, body.seat, sid)
            if not await store.claim(conn, event_id, body.seat, sid):
                return problem(409, "seat_taken")
    else:
        now = time.time()
        owner = holds.get((event_id, body.seat))
        if owner and owner[0] != sid and owner[1] > now:
            return problem(409, "seat_taken")
        old = carts.pop(sid, None)
        if old:
            holds.pop((old[0], old[1]), None)
        holds[(event_id, body.seat)] = (sid, now + config.HOLD_SECONDS)
        carts[sid] = (event_id, body.seat, now + config.HOLD_SECONDS)
    return {"held": body.seat, "seat": store.seat_label(ev, body.seat), "seconds": config.HOLD_SECONDS}


async def cart_of(sid: str, event_id: int | None = None) -> tuple[int, int] | None:
    if config.CART_STORE == "db":
        return await store.held_by(sid, event_id)
    cart = carts.get(sid)
    return (cart[0], cart[1]) if cart and cart[2] > time.time() else None


def forget_cart(sid: str) -> None:
    cart = carts.pop(sid, None)
    if cart:
        holds.pop((cart[0], cart[1]), None)


@app.get("/cart")
async def get_cart(request: Request):
    cart = await cart_of(request.state.sid, cart_event(request))
    if cart is None:
        return {"cart": None}
    ev = await store.event(cart[0])
    return {"cart": {"event": cart[0], "seat": cart[1], "label": store.seat_label(ev, cart[1])}}


class Checkout(BaseModel):
    email: str
    # Who is buying, as three tokens: the card, the device, the address. A purchase may come without them.
    card: str | None = None
    device: str | None = None
    addr: str | None = None


@app.post("/checkout")
async def checkout(body: Checkout, request: Request):
    """Buy the seat in the cart: hold it, charge the card, mark the order paid, send the ticket."""
    sid = request.state.sid
    cart = await cart_of(sid, cart_event(request))
    if cart is None:
        return problem(409, "cart_empty")
    event_id, seat_id = cart
    ev = await store.event(event_id)

    # 1. Hold the seat and write the order. The database decides who gets the seat.
    with step("1. hold the seat and write the order"):
        status, order_id = await store.start_order(
            event_id, seat_id, sid, body.email, body.card, body.device, body.addr
        )
    if status != "ok":
        forget_cart(sid)
        return problem(403 if status == "limit_reached" else 409, status)

    # 2. Charge the card. This is a call to another company.
    try:
        with step("2. charge the card"):
            reply = await state.http.post(
                f"{config.PAYMENTS_URL}/charges",
                json={"order": order_id, "amount_cents": ev["price_cents"], "card": body.card or "tok_demo"},
                headers={"Idempotency-Key": f"order-{order_id}"},
            )
            reply.raise_for_status()
            charge_id = reply.json()["charge"]
    except httpx.HTTPError:
        await store.mark_failed(order_id)
        await store.release(event_id, seat_id, order_id)
        forget_cart(sid)
        return problem(402, "payment_failed")

    # 3. Mark the order paid and the seat sold. If the seat is no longer ours, give the money back.
    with step("3. mark the order paid and the seat sold"):
        paid = await store.mark_paid(order_id, event_id, seat_id, charge_id)
    if not paid:
        await state.http.post(f"{config.PAYMENTS_URL}/refunds", json={"order": order_id, "charge": charge_id})
        await store.mark_failed(order_id)
        forget_cart(sid)
        return problem(409, "seat_lost")
    forget_cart(sid)

    # 4. The ticket: here and now, or as a job for a worker.
    if config.TICKETS == "queue":
        with step("4. put the ticket job on the queue"):
            await state.feeds.queue_ticket(order_id)
        ticket_state = "on its way"
    else:
        with step("4. make the ticket and email it"):
            await ticket.send(state.http, order_id)
        ticket_state = "emailed"

    # 5. Tell whoever else wants to hear about a sale.
    if config.SALES_FEED != "off":
        with step("5. write the sale to the event log" if config.SALES_FEED == "log" else "5. tell the sales queue"):
            await state.feeds.announce_sale(
                {"order": order_id, "event": event_id, "seat": seat_id, "email": body.email,
                 "amount_cents": ev["price_cents"], "card": body.card, "device": body.device, "addr": body.addr}
            )
    if config.TELEMETRY == "on":
        telemetry.SOLD.inc()

    return {
        "order": order_id,
        "seat": store.seat_label(ev, seat_id),
        "price": f"${ev['price_cents'] / 100:.2f}",
        "ticket": ticket_state,
    }


# --- Two pages that only read. With a replica (REPLICA_URL) they ask the replica, and the purchase never does. ---


@app.get("/tickets")
async def my_tickets(email: str, response: Response):
    """A buyer's own tickets: every paid order under one email address."""
    started = time.perf_counter()
    asked, rows = await store.tickets_of(email)
    response.headers["X-Read-From"] = asked
    tickets = []
    for order_id, event_id, seat_id, paid_at in rows:
        ev = await store.event(event_id)
        tickets.append({"order": order_id, "event": ev["name"], "seat": store.seat_label(ev, seat_id),
                        "paid_at": paid_at.isoformat()})
    return {"email": email, "tickets": tickets, "read_from": asked,
            "ms": round((time.perf_counter() - started) * 1000, 1)}


@app.get("/reports/sales")
async def sales_report(response: Response):
    """The promoter's report: every event, section by section. Heavy on purpose (see store.REPORT)."""
    started = time.perf_counter()
    asked, rows, buyers, counted = await store.sales_report()
    response.headers["X-Read-From"] = asked
    sections = [
        {"event": name, "section": section, "seats": seats, "sold": sold, "held": held, "buyers": people,
         "dollars": cents / 100, "last_sale": last.isoformat() if last else None}
        for _, name, section, seats, sold, held, people, cents, last in rows
    ]
    return {
        "read_from": asked,
        "ms": round((time.perf_counter() - started) * 1000, 1),
        "tickets_sold": sum(row["sold"] for row in sections),
        "dollars": sum(row["dollars"] for row in sections),
        "buyers": buyers,
        "buyers_counted_by_each_database": counted,
        "sections": sections,
    }
