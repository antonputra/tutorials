"""Everything the app asks the database."""
import asyncio
from contextlib import asynccontextmanager, nullcontext

from psycopg_pool import AsyncConnectionPool

from . import config


def _pool(url: str) -> AsyncConnectionPool:
    """This copy's connections to one database: one at first, at most DB_POOL of them."""
    return AsyncConnectionPool(
        url,
        min_size=1,
        max_size=config.DB_POOL,
        open=False,
        kwargs={"autocommit": True, "options": f"-c timezone={config.TIMEZONE}"},
    )


# The main database.
pool = _pool(config.DATABASE_URL)
# A read replica, when there is one: the read-only pages ask it, and nothing else does.
replica = _pool(config.REPLICA_URL) if config.REPLICA_URL else None
# Shards, when there are some: each has the seats and the orders of its own events, and the main database is not asked.
shards = [_pool(url) for url in config.SHARD_URLS]


def _in_use() -> list[AsyncConnectionPool]:
    return shards if shards else [pool] + ([replica] if replica else [])


async def start() -> None:
    for db in _in_use():
        await db.open()


async def stop() -> None:
    for db in _in_use():
        await db.close()


def home(event_id: int | None = None, order_id: int | None = None) -> AsyncConnectionPool:
    """The database that has an event's seats and orders, or one order.

    With shards the event's number picks it: of four shards, event 5 lives on shard 1. An order's number says
    where the order is in the same way, because shard 1 gives its orders only the numbers 2, 6, 10 and so on.
    """
    if not shards:
        return pool
    if event_id is not None:
        return shards[event_id % len(shards)]
    return shards[(order_id - 1) % len(shards)]


@asynccontextmanager
async def connection(db: AsyncConnectionPool | None = None):
    """One of this copy's connections to a database. When all are busy, the request waits here for one."""
    db = db or pool
    if config.TELEMETRY == "on":
        from . import telemetry

        waiting = telemetry.step("wait for a free database connection")
    else:
        waiting = nullcontext()
    taking = db.connection()
    with waiting:
        conn = await taking.__aenter__()
    try:
        yield conn
    except BaseException as error:
        if not await taking.__aexit__(type(error), error, error.__traceback__):
            raise
    else:
        await taking.__aexit__(None, None, None)


_events: dict[int, dict] = {}


async def event(event_id: int) -> dict | None:
    """An event's fixed facts. They never change during a sale, so each copy reads them once."""
    if event_id not in _events:
        async with connection(home(event_id)) as conn:
            cur = await conn.execute(
                "SELECT id, name, venue, starts_at, price_cents, seats, per_row, per_section"
                " FROM events WHERE id = %s",
                (event_id,),
            )
            row = await cur.fetchone()
        if row is None:
            return None
        keys = ("id", "name", "venue", "starts_at", "price_cents", "seats", "per_row", "per_section")
        _events[event_id] = dict(zip(keys, row))
    return _events[event_id]


def seat_label(ev: dict, seat_id: int) -> str:
    """Seat 114 of the club is "Row F, Seat 14"."""
    n = seat_id - 1
    section = ""
    if ev["per_section"]:
        section = f"Section {101 + n // ev['per_section']}, "
        n %= ev["per_section"]
    row, number = divmod(n, ev["per_row"])
    letters = ""
    row += 1
    while row:
        row, r = divmod(row - 1, 26)
        letters = chr(65 + r) + letters
    return f"{section}Row {letters}, Seat {number + 1}"


async def seat_map(event_id: int) -> str:
    """One letter per seat, in seat order: f free, h held, s sold. The database reads every row of the event."""
    async with connection(home(event_id)) as conn:
        cur = await conn.execute(
            "SELECT string_agg(left(status, 1), '' ORDER BY seat_id) FROM seats WHERE event_id = %s",
            (event_id,),
        )
        row = await cur.fetchone()
    return row[0] or ""


# A buyer may take a seat that is free, a seat whose hold ran out, or the seat they already hold.
# They may not take a seat that has a purchase in progress (order_id is set), not even their own.
CLAIM = (
    "UPDATE seats SET status = 'held', held_by = %(sid)s, order_id = NULL,"
    " held_until = now() + make_interval(secs => %(hold)s)"
    " WHERE event_id = %(event)s AND seat_id = %(seat)s"
    " AND (status = 'free' OR (status = 'held' AND (held_until < now() OR (held_by = %(sid)s AND order_id IS NULL))))"
)


async def claim(conn, event_id: int, seat_id: int, sid: str) -> bool:
    """Hold a seat for one buyer. One seat, one buyer: the database changes the row for one of them only."""
    cur = await conn.execute(
        CLAIM, {"sid": sid, "hold": config.HOLD_SECONDS, "event": event_id, "seat": seat_id}
    )
    return cur.rowcount == 1


async def release_others(conn, event_id: int, seat_id: int, sid: str) -> None:
    """A cart holds one seat: let go of any other seat this buyer holds, unless a purchase of it is in progress."""
    await conn.execute(
        "UPDATE seats SET status = 'free', held_by = NULL, held_until = NULL"
        " WHERE held_by = %s AND status = 'held' AND order_id IS NULL AND NOT (event_id = %s AND seat_id = %s)",
        (sid, event_id, seat_id),
    )


async def held_by(sid: str, event_id: int | None = None) -> tuple[int, int] | None:
    """The seat in this buyer's cart, read from the database.

    With shards, the event the buyer last picked a seat for says which database to ask. Without that hint
    every shard is asked in turn.
    """
    for db in [home(event_id)] if event_id is not None or not shards else shards:
        async with connection(db) as conn:
            cur = await conn.execute(
                "SELECT event_id, seat_id FROM seats"
                " WHERE held_by = %s AND status = 'held' AND held_until > now() AND order_id IS NULL LIMIT 1",
                (sid,),
            )
            row = await cur.fetchone()
        if row:
            return (row[0], row[1])
    return None


async def let_go(sid: str, event_id: int) -> None:
    """With shards: the buyer's cart moves to an event on another database, so the old seat is let go where it is."""
    async with connection(home(event_id)) as conn:
        await conn.execute(
            "UPDATE seats SET status = 'free', held_by = NULL, held_until = NULL"
            " WHERE held_by = %s AND status = 'held' AND order_id IS NULL",
            (sid,),
        )


async def release(event_id: int, seat_id: int, order_id: int) -> None:
    """The purchase did not happen: the seat goes back on sale."""
    async with connection(home(event_id)) as conn:
        await conn.execute(
            "UPDATE seats SET status = 'free', held_by = NULL, held_until = NULL, order_id = NULL"
            " WHERE event_id = %s AND seat_id = %s AND status = 'held' AND order_id = %s",
            (event_id, seat_id, order_id),
        )


_buyer_fields: bool | None = None


async def has_buyer_fields(conn) -> bool:
    """Does this database's orders table have the card, device and addr columns? Asked once per copy.

    A database made before those columns (db/buyer-fields.sql adds them) still works: its orders go without.
    """
    global _buyer_fields
    if _buyer_fields is None:
        cur = await conn.execute(
            "SELECT count(*) FROM information_schema.columns"
            " WHERE table_name = 'orders' AND column_name IN ('card', 'device', 'addr')"
        )
        _buyer_fields = (await cur.fetchone())[0] == 3
    return _buyer_fields


async def start_order(
    event_id: int, seat_id: int, sid: str, email: str,
    card: str | None = None, device: str | None = None, addr: str | None = None,
) -> tuple[str, int | None]:
    """Step 1 of a purchase: check the buyer's limit, hold the seat, write the order. One transaction."""
    async with connection(home(event_id)) as conn:
        with_fields = (card or device or addr) and await has_buyer_fields(conn)
        async with conn.transaction():
            cur = await conn.execute(
                "SELECT count(*) FROM orders WHERE email = %s AND event_id = %s AND status = 'paid'",
                (email, event_id),
            )
            if (await cur.fetchone())[0] >= config.PURCHASE_LIMIT:
                return "limit_reached", None
            if not await claim(conn, event_id, seat_id, sid):
                return "seat_taken", None
            if with_fields:
                cur = await conn.execute(
                    "INSERT INTO orders (event_id, seat_id, email, card, device, addr)"
                    " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                    (event_id, seat_id, email, card, device, addr),
                )
            else:
                cur = await conn.execute(
                    "INSERT INTO orders (event_id, seat_id, email) VALUES (%s, %s, %s) RETURNING id",
                    (event_id, seat_id, email),
                )
            order_id = (await cur.fetchone())[0]
            await conn.execute(
                "UPDATE seats SET order_id = %s WHERE event_id = %s AND seat_id = %s",
                (order_id, event_id, seat_id),
            )
    return "ok", order_id


async def mark_paid(order_id: int, event_id: int, seat_id: int, charge_id: str) -> bool:
    """Step 3 of a purchase: the order is paid and the seat is sold. One transaction.

    False when the seat is no longer held for this order: the purchase took longer than the hold.
    """
    async with connection(home(event_id)) as conn:
        async with conn.transaction():
            cur = await conn.execute(
                "UPDATE seats SET status = 'sold', held_by = NULL, held_until = NULL"
                " WHERE event_id = %s AND seat_id = %s AND status = 'held' AND order_id = %s",
                (event_id, seat_id, order_id),
            )
            if cur.rowcount != 1:
                return False
            await conn.execute(
                "UPDATE orders SET status = 'paid', charge_id = %s, paid_at = now() WHERE id = %s",
                (charge_id, order_id),
            )
    return True


async def mark_failed(order_id: int) -> None:
    async with connection(home(order_id=order_id)) as conn:
        await conn.execute("UPDATE orders SET status = 'failed' WHERE id = %s", (order_id,))


async def order(order_id: int) -> dict | None:
    async with connection(home(order_id=order_id)) as conn:
        cur = await conn.execute(
            "SELECT id, event_id, seat_id, email, status FROM orders WHERE id = %s", (order_id,)
        )
        row = await cur.fetchone()
    return dict(zip(("id", "event_id", "seat_id", "email", "status"), row)) if row else None


# --- The read-only pages. They ask every shard, or the replica, or the main database. ---


def readers() -> tuple[str, list[AsyncConnectionPool]]:
    if shards:
        return f"{len(shards)} shards", shards
    if replica:
        return "the replica", [replica]
    return "the main database", [pool]


async def _ask(db: AsyncConnectionPool, query: str, values: tuple = ()) -> list[tuple]:
    async with connection(db) as conn:
        cur = await conn.execute(query, values)
        return await cur.fetchall()


async def tickets_of(email: str) -> tuple[str, list[tuple]]:
    """A buyer's own tickets: every paid order under one email address, whatever the event.

    The email address does not say which shard has an order, so with shards every one of them is asked.
    """
    name, dbs = readers()
    answers = await asyncio.gather(*(
        _ask(db, "SELECT id, event_id, seat_id, paid_at FROM orders WHERE email = %s AND status = 'paid'", (email,))
        for db in dbs
    ))
    return name, sorted(row for rows in answers for row in rows)


# The promoter's report: every event and section, with its seats, its sales, its buyers and its money.
# It is heavy on purpose: each time, it reads every seat and every paid order, and keeps no running totals.
REPORT = """
SELECT e.id, e.name, 101 + (s.seat_id - 1) / nullif(e.per_section, 0) AS section,
       count(*) AS seats,
       count(*) FILTER (WHERE s.status = 'sold') AS sold,
       count(*) FILTER (WHERE s.status = 'held') AS held,
       count(DISTINCT o.email) AS buyers,
       coalesce(sum(e.price_cents) FILTER (WHERE o.id IS NOT NULL), 0) AS cents,
       max(o.paid_at) AS last_sale
FROM seats s
JOIN events e ON e.id = s.event_id
LEFT JOIN orders o ON o.id = s.order_id AND o.status = 'paid'
GROUP BY e.id, e.name, 3
ORDER BY e.id, 3
"""


async def sales_report() -> tuple[str, list[tuple], int, list[int]]:
    """The report's rows, and how many different buyers there are in all.

    One database counts its buyers itself. Shards cannot: a buyer of two events may be on two of them, so each
    shard sends its buyers' addresses and the app counts every address once.
    """
    name, dbs = readers()
    parts = await asyncio.gather(*(_ask(db, REPORT) for db in dbs))
    rows = sorted((row for part in parts for row in part), key=lambda row: (row[0], row[2] or 0))
    if len(dbs) == 1:
        counted = [(await _ask(dbs[0], "SELECT count(DISTINCT email) FROM orders WHERE status = 'paid'"))[0][0]]
        return name, rows, counted[0], counted
    lists = await asyncio.gather(*(_ask(db, "SELECT DISTINCT email FROM orders WHERE status = 'paid'") for db in dbs))
    return name, rows, len({email for part in lists for (email,) in part}), [len(part) for part in lists]
