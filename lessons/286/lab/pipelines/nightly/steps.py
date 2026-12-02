"""The nightly job's four steps, written once: the plain script (nightly.py) and Airflow's pipeline (dags/) both call them.

  extract(day, shard)  one shard's orders of that day (New York time), as a CSV file in the file store
  transform(day)       the day's files joined with the events: the price, the event's name and venue, the day;
                       and one line per card: tickets, accounts (emails), events
  load(day)            the transformed files into the warehouse (ClickHouse reads them from the file store itself)
  check(day)           the orders in the shards against the rows in the warehouse, for that day

The file store is SeaweedFS's S3 gateway, with no keys (the lab's own, on its own network), reached with plain HTTP.
"""
import csv
import io
import os
import sys
import time
from collections import defaultdict

import httpx
import psycopg

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import split  # noqa: E402

FILES = os.environ.get("PIPE_FILES", "http://p-files:8333")
BUCKET = os.environ.get("PIPE_BUCKET", "lake")
WAREHOUSE = os.environ.get("PIPE_WAREHOUSE", "http://p-warehouse:8123")
CONNECT_TIMEOUT = 5

# The extract's columns. Times are written in UTC with milliseconds, one fixed format for every reader.
ORDER_COLUMNS = ("id, event_id, seat_id, email, status, "
                 "to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.MS') AS created_at, "
                 "to_char(paid_at AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.MS') AS paid_at, card, device, addr")


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)


# --- the file store ---

def put(key: str, body: bytes) -> None:
    httpx.put(f"{FILES}/{BUCKET}/{key}", content=body, timeout=60).raise_for_status()


def get(key: str) -> bytes:
    r = httpx.get(f"{FILES}/{BUCKET}/{key}", timeout=60)
    r.raise_for_status()
    return r.content


def make_bucket() -> None:
    r = httpx.put(f"{FILES}/{BUCKET}", timeout=30)
    if r.status_code not in (200, 409):
        r.raise_for_status()


# --- the warehouse ---

def ask(sql: str) -> str:
    r = httpx.post(WAREHOUSE, content=sql.encode(), timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f"warehouse said {r.status_code}: {r.text.strip()[:400]}")
    return r.text


# --- the four steps ---

def extract(day: str, shard: int) -> int:
    """One shard's orders of one New York day, to extract/day=<day>/shard=<n>.csv. Returns the rows."""
    started = time.time()
    with psycopg.connect(split.url(shard), connect_timeout=CONNECT_TIMEOUT, options="-c timezone=UTC") as conn:
        buf = io.BytesIO()
        with conn.cursor() as cur:
            query = (f"COPY (SELECT {ORDER_COLUMNS} FROM orders "
                     f"WHERE created_at >= '{day}'::timestamp AT TIME ZONE 'America/New_York' "
                     f"AND created_at < ('{day}'::date + 1)::timestamp AT TIME ZONE 'America/New_York' ORDER BY id) "
                     f"TO STDOUT WITH (FORMAT csv, HEADER)")
            with cur.copy(query) as cp:
                for chunk in cp:
                    buf.write(chunk)
            if shard == 0:   # every shard has every event: one copy of the events is enough
                ev = io.BytesIO()
                with cur.copy("COPY (SELECT id, name, venue, price_cents FROM events ORDER BY id) "
                              "TO STDOUT WITH (FORMAT csv, HEADER)") as cp:
                    for chunk in cp:
                        ev.write(chunk)
                put(f"extract/day={day}/events.csv", ev.getvalue())
    data = buf.getvalue()
    rows = data.count(b"\n") - 1
    put(f"extract/day={day}/shard={shard}.csv", data)
    say(f"extract {day} shard {shard} ({split.SHARDS[shard]}): {rows:,} orders, {len(data):,} bytes, "
        f"{time.time() - started:.2f} s")
    return rows


def transform_rows(day: str, shards: list[int], events_csv: bytes, shard_csvs: dict[int, bytes]):
    events = {int(r["id"]): r for r in csv.DictReader(io.StringIO(events_csv.decode()))}
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["id", "event_id", "event_name", "venue", "seat_id", "email", "status", "amount_cents",
                "created_at", "paid_at", "day", "card", "device", "addr", "shard"])
    cards = defaultdict(lambda: [0, set(), set(), None, None])
    n = 0
    for shard in shards:
        for r in csv.DictReader(io.StringIO(shard_csvs[shard].decode())):
            ev = events[int(r["event_id"])]
            w.writerow([r["id"], r["event_id"], ev["name"], ev["venue"], r["seat_id"], r["email"], r["status"],
                        ev["price_cents"], r["created_at"][:23], (r["paid_at"] or "")[:23] or "\\N", day,
                        r["card"] or "\\N", r["device"] or "\\N", r["addr"] or "\\N", shard])
            n += 1
            if r["status"] == "paid" and r["card"]:
                c = cards[r["card"]]
                c[0] += 1
                c[1].add(r["email"])
                c[2].add(r["event_id"])
                c[3] = min(c[3] or r["created_at"], r["created_at"])
                c[4] = max(c[4] or r["created_at"], r["created_at"])
    cw = io.StringIO()
    w2 = csv.writer(cw, lineterminator="\n")
    w2.writerow(["day", "card", "tickets", "accounts", "events", "first_at", "last_at"])
    for card, (t, emails, evs, first, last) in sorted(cards.items()):
        w2.writerow([day, card, t, len(emails), len(evs), first[:23], last[:23]])
    return n, out.getvalue().encode(), cw.getvalue().encode()


def transform(day: str, shards: list[int] | None = None) -> int:
    """The day's files, joined with the events, to transformed/day=<day>/orders-<shards>.csv and cards-<shards>.csv."""
    started = time.time()
    shards = list(range(len(split.SHARDS))) if shards is None else shards
    tag = "all" if len(shards) == len(split.SHARDS) else "shard" + "-".join(map(str, shards))
    events_csv = get(f"extract/day={day}/events.csv")
    shard_csvs = {s: get(f"extract/day={day}/shard={s}.csv") for s in shards}
    n, orders, cards = transform_rows(day, shards, events_csv, shard_csvs)
    put(f"transformed/day={day}/orders-{tag}.csv", orders)
    put(f"transformed/day={day}/cards-{tag}.csv", cards)
    say(f"transform {day} shards {shards}: {n:,} orders, {cards.count(b'\n') - 1:,} cards, {time.time() - started:.2f} s")
    return n


def load(day: str, shards: list[int] | None = None, replace: bool = False) -> int:
    """The transformed files into the warehouse. replace=True first takes the day's rows out, so a second run of the
    same day leaves the same rows (Airflow's pipeline); replace=False only adds (the plain script)."""
    started = time.time()
    shards = list(range(len(split.SHARDS))) if shards is None else shards
    tag = "all" if len(shards) == len(split.SHARDS) else "shard" + "-".join(map(str, shards))
    if replace:
        ask(f"DELETE FROM warehouse.orders WHERE day = '{day}'")
        ask(f"DELETE FROM warehouse.cards_daily WHERE day = '{day}'")
    src = f"{FILES}/{BUCKET}/transformed/day={day}"
    ask(f"INSERT INTO warehouse.orders SELECT * FROM s3('{src}/orders-{tag}.csv', NOSIGN, 'CSVWithNames') "
        f"SETTINGS format_csv_null_representation = '\\\\N'")
    ask(f"INSERT INTO warehouse.cards_daily SELECT * FROM s3('{src}/cards-{tag}.csv', NOSIGN, 'CSVWithNames')")
    rows = int(ask(f"SELECT count() FROM warehouse.orders WHERE day = '{day}'"))
    say(f"load {day} shards {shards}{' (the day replaced)' if replace else ''}: the warehouse now has {rows:,} orders "
        f"for {day}, {time.time() - started:.2f} s")
    return rows


def count_in_shards(day: str) -> dict[int, int]:
    counts = {}
    for shard in range(len(split.SHARDS)):
        with psycopg.connect(split.url(shard), connect_timeout=CONNECT_TIMEOUT) as conn:
            counts[shard] = conn.execute(
                f"SELECT count(*) FROM orders WHERE created_at >= '{day}'::timestamp AT TIME ZONE 'America/New_York' "
                f"AND created_at < ('{day}'::date + 1)::timestamp AT TIME ZONE 'America/New_York'").fetchone()[0]
    return counts


def check(day: str) -> bool:
    """The shards' orders of the day against the warehouse's, shard by shard. True when they agree."""
    in_shards = count_in_shards(day)
    got = {int(s): int(n) for s, n in (line.split("\t") for line in ask(
        f"SELECT shard, count() FROM warehouse.orders WHERE day = '{day}' GROUP BY shard ORDER BY shard").split("\n")
        if line)}
    ok = True
    for shard, want in in_shards.items():
        have = got.get(shard, 0)
        ok &= have == want
        say(f"check {day} shard {shard}: {want:,} orders in the shard, {have:,} in the warehouse"
            f"{'' if have == want else '  <- DIFFERENT'}")
    say(f"check {day}: {'OK' if ok else 'THE WAREHOUSE DOES NOT MATCH THE SHARDS'}")
    return ok


def suspicious_cards(day: str, tickets: int = 4, accounts: int = 2) -> str:
    """The question the nightly job can answer the morning after: cards used for many tickets or by many accounts."""
    return ask(f"SELECT card, tickets, accounts, events, first_at, last_at FROM warehouse.cards_daily "
               f"WHERE day = '{day}' AND (tickets > {tickets} OR accounts > {accounts}) "
               f"ORDER BY tickets DESC FORMAT PrettyCompactMonoBlock")
