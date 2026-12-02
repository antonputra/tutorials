"""Stage 5: years of orders in the four shards, from a seeded maker (the same seed gives the same rows).

  python /pipelines/history.py --seed 5 [--shards 0,1,2,3] [--start 2022-01-01] [--end 2026-11-24]
                               [--big-day 2026-11-14 --big-orders 4000000] [--dry-run]
--dry-run makes the same rows without writing them, and prints each shard's SHA-256 of its rows.

What it makes, all made up:
- 6,000 past and coming events (numbers 1001 to 7000) at 30 venues, written to every shard's `events` table, as the
  lab's own nine events are. Their seats are not written: only their orders.
- Every day from --start to --end, orders for the events on sale that day: about 4,000 a day in early 2022, growing
  to about 29,000 a day in late 2026, more on Fridays and in the fall. Each order goes to the shard of its event
  (split.py). 97 in 100 are paid; the others failed and hold no seat.
- Each order has a buyer (an email), and the buyer's card, device and address as tokens (card_h0001234 ...).
- --big-day: one day with --big-orders more orders, for 70 extra stadium nights that go on sale that day.
Each shard's orders are numbered as the app numbers them there (shard k: k + 1, k + 5 ...), in time order.
"""
from __future__ import annotations

import argparse
import bisect
import hashlib
import datetime as dt
import math
import multiprocessing
import random
import sys
import time
from zoneinfo import ZoneInfo

sys.path.insert(0, "/pipelines")
import split  # noqa: E402

NY = ZoneInfo("America/New_York")
VENUES = [  # name, city, seats: every name made up
    ("Riverside Club", "Chicago, IL", 200), ("Maple Street Theater", "Boston, MA", 2000),
    ("Lakeshore Arena", "Cleveland, OH", 18000), ("Union Field", "Philadelphia, PA", 60000),
    ("Harbor Hall", "Seattle, WA", 3200), ("Cedar Point Amphitheater", "Denver, CO", 9000),
    ("Old Mill Ballroom", "Nashville, TN", 1200), ("Bayview Arena", "San Diego, CA", 15000),
    ("Copper Canyon Center", "Phoenix, AZ", 12000), ("Prairie Fieldhouse", "Omaha, NE", 7000),
    ("Granite State Theater", "Manchester, NH", 1800), ("Magnolia Hall", "Atlanta, GA", 2600),
    ("Lone Star Pavilion", "Austin, TX", 14000), ("Golden Gate Club", "San Francisco, CA", 600),
    ("Bluegrass Arena", "Louisville, KY", 16000), ("Mesa Verde Stadium", "Las Vegas, NV", 50000),
    ("Hudson Yards Hall", "New York, NY", 5500), ("Pinecrest Theater", "Portland, OR", 2200),
    ("Gulf Coast Arena", "Houston, TX", 19000), ("Great Lakes Stadium", "Detroit, MI", 65000),
    ("Blue Ridge Music Hall", "Asheville, NC", 1400), ("Sunset Strip Club", "Los Angeles, CA", 500),
    ("Twin Rivers Arena", "Minneapolis, MN", 17000), ("Liberty Bell Theater", "Philadelphia, PA", 2400),
    ("Desert Sky Amphitheater", "Albuquerque, NM", 8000), ("Crescent City Hall", "New Orleans, LA", 3000),
    ("Ozark Pavilion", "Kansas City, MO", 10000), ("Capitol Theater", "Washington, DC", 2800),
    ("Silver Lake Club", "Los Angeles, CA", 350), ("Evergreen Field", "Charlotte, NC", 70000),
]
KINDS = [("Concert", 6), ("Game", 3), ("Comedy night", 2), ("Theater show", 2), ("Festival day", 1)]
FIRST_ID, N_EVENTS = 1001, 6000
HOURS = [1, 1, 1, 1, 1, 1, 2, 3, 5, 8, 14, 12, 9, 8, 7, 7, 7, 8, 9, 10, 10, 8, 5, 2]   # sales by hour, New York time
CUM_HOURS = [sum(HOURS[: i + 1]) for i in range(24)]


def make_events(seed: int, big_day: dt.date | None) -> list[dict]:
    rng = random.Random(f"{seed}:events")
    first, last = dt.date(2022, 3, 1), dt.date(2027, 6, 30)
    kinds, kind_w = zip(*KINDS)
    events = []
    for i in range(N_EVENTS):
        name, city, seats = rng.choice(VENUES)
        kind = rng.choices(kinds, kind_w)[0]
        day = first + dt.timedelta(days=rng.randrange((last - first).days))
        starts = dt.datetime.combine(day, dt.time(rng.choice([19, 19, 20, 20, 20, 21]), rng.choice([0, 0, 30])), NY)
        events.append({
            "id": FIRST_ID + i, "name": f"{kind} {FIRST_ID + i}", "venue": name, "city": city, "starts_at": starts,
            "price_cents": rng.choice([2500, 3500, 4500, 5900, 7500, 8900, 12900, 15900, 19900]),
            "seats": seats, "opens": day - dt.timedelta(days=rng.randint(30, 150)),
            "weight": math.exp(rng.gauss(0, 1.0)) * math.sqrt(seats), "big": False,
        })
    if big_day:   # 70 stadium nights of one tour, all on sale from the big day on
        for j in range(70):
            day = big_day + dt.timedelta(days=200 + j * 3)
            name, city, seats = ("Evergreen Field", "Charlotte, NC", 70000) if j % 2 else ("Great Lakes Stadium", "Detroit, MI", 65000)
            events.append({
                "id": FIRST_ID + N_EVENTS + j, "name": f"Stadium tour, night {j + 1}", "venue": name, "city": city,
                "starts_at": dt.datetime.combine(day, dt.time(19, 30), NY), "price_cents": 15900, "seats": seats,
                "opens": big_day, "weight": 1.0, "big": True,
            })
    return events


def day_total(day: dt.date, start: dt.date, rng: random.Random) -> float:
    years = (day - dt.date(2022, 1, 1)).days / 365.25
    weekday = [0.9, 0.9, 0.95, 1.0, 1.35, 1.15, 0.85][day.weekday()]     # Friday is on-sale day
    season = 1.0 + 0.18 * math.sin((day.timetuple().tm_yday - 200) / 365.25 * 2 * math.pi)
    return 4000 * math.exp(0.405 * years) * weekday * season * rng.uniform(0.85, 1.15)


def utc_text(local: dt.datetime) -> str:
    return local.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f+00")


def one_shard(args: argparse.Namespace, shard: int) -> str:
    started = time.time()
    big_day = dt.date.fromisoformat(args.big_day) if args.big_day else None
    events = make_events(args.seed, big_day)
    mine = [e for e in events if split.shard_of(e["id"]) == shard]
    sold = {e["id"]: 0 for e in mine}
    start, end = dt.date.fromisoformat(args.start), dt.date.fromisoformat(args.end)
    n_shards = len(split.SHARDS)
    next_id = shard + 1
    rows = 0
    digest = hashlib.sha256() if args.dry_run else None
    if not args.dry_run:
        import psycopg
    conn = None if args.dry_run else psycopg.connect(split.url(shard), autocommit=True)
    if conn:
        with conn.cursor() as cur:
            with cur.copy("COPY events (id, name, venue, starts_at, price_cents, seats, per_row, per_section) FROM STDIN") as cp:
                for e in events:
                    cp.write_row((e["id"], e["name"], f"{e['venue']}, {e['city']}", e["starts_at"], e["price_cents"],
                                  e["seats"], 25, 0))
            # The secondary indexes are made after the load, which is faster; the order's number is given here.
            cur.execute("DROP INDEX IF EXISTS one_seat_one_buyer, orders_by_buyer, orders_by_day")
            cur.execute("ALTER TABLE orders ALTER COLUMN id SET GENERATED BY DEFAULT")
    copy_ctx = conn.cursor().copy(
        "COPY orders (id, event_id, seat_id, email, status, created_at, paid_at, card, device, addr) FROM STDIN"
    ) if conn else None
    cp = copy_ctx.__enter__() if copy_ctx else None
    day = start
    while day <= end:
        rng = random.Random(f"{args.seed}:{day}:{shard}")
        on_sale_all = [e for e in events if e["opens"] <= day < e["starts_at"].date()]
        w_all = sum(e["weight"] for e in on_sale_all if not e["big"])
        open_mine = [e for e in on_sale_all if split.shard_of(e["id"]) == shard and sold[e["id"]] < e["seats"]]
        n = 0
        plan = []   # (kind, events, count)
        normal = [e for e in open_mine if not e["big"]]
        if normal and w_all:
            n = int(day_total(day, start, rng) * sum(e["weight"] for e in normal) / w_all)
            plan.append(normal)
        else:
            plan.append([])
        counts = [n]
        if big_day and day == big_day:
            bigs = [e for e in open_mine if e["big"]]
            plan.append(bigs)
            counts.append(int(args.big_orders * len(bigs) / 70))
        day_rows = []
        offset_start = dt.datetime.combine(day, dt.time(0), NY)
        pool = int(150000 * math.exp(0.405 * (day - dt.date(2022, 1, 1)).days / 365.25))
        for group, count in zip(plan, counts):
            if not group or count <= 0:
                continue
            cum, total = [], 0.0
            for e in group:
                total += e["weight"]
                cum.append(total)
            for _ in range(count):
                e = group[bisect.bisect_left(cum, rng.random() * total)]
                if sold[e["id"]] >= e["seats"]:
                    continue                              # sold out: this buyer goes away
                sec = bisect.bisect_left(CUM_HOURS, rng.random() * CUM_HOURS[-1]) * 3600 + rng.randrange(3600)
                buyer = rng.randrange(1, pool)
                paid = rng.random() < 0.97
                seat = sold[e["id"]] + 1
                if paid:
                    sold[e["id"]] = seat
                day_rows.append((sec, rng.random(), e["id"], seat, buyer, paid))
        day_rows.sort()
        for sec, frac, event_id, seat, buyer, paid in day_rows:
            created = offset_start + dt.timedelta(seconds=sec + frac)
            paid_text = utc_text(created + dt.timedelta(seconds=1 + 2 * frac)) if paid else "\\N"
            line = (f"{next_id}\t{event_id}\t{seat}\tbuyer-h{buyer:07d}@example.com\t{'paid' if paid else 'failed'}\t"
                    f"{utc_text(created)}\t{paid_text}\tcard_h{buyer:07d}\tdev_h{buyer:07d}\taddr_h{buyer:07d}\n")
            next_id += n_shards
            rows += 1
            if cp:
                cp.write(line)
            else:
                digest.update(line.encode())
        day += dt.timedelta(days=1)
    if copy_ctx:
        copy_ctx.__exit__(None, None, None)
    copied = time.time() - started
    if conn:
        with conn.cursor() as cur:
            cur.execute("ALTER TABLE orders ALTER COLUMN id SET GENERATED ALWAYS")
            cur.execute(f"ALTER TABLE orders ALTER COLUMN id RESTART WITH {next_id}")
            cur.execute("CREATE UNIQUE INDEX one_seat_one_buyer ON orders (event_id, seat_id) WHERE status = 'paid'")
            cur.execute("CREATE INDEX orders_by_buyer ON orders (email, event_id)")
            cur.execute("CREATE INDEX orders_by_day ON orders (created_at)")
            cur.execute("VACUUM ANALYZE orders")
            cur.execute("VACUUM ANALYZE events")
        conn.close()
    if digest:
        return f"shard {shard}: {rows:,} orders made, not written; SHA-256 of its rows {digest.hexdigest()}"
    return (f"shard {shard}: {rows:,} orders in {copied:.0f} s, indexes and vacuum {time.time() - started - copied:.0f} s; "
            f"the next order number here is {next_id:,}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--shards", default=",".join(str(i) for i in range(len(split.SHARDS))))
    ap.add_argument("--start", default="2022-01-01")
    ap.add_argument("--end", default="2026-11-24")
    ap.add_argument("--big-day")
    ap.add_argument("--big-orders", type=int, default=4_000_000)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    shards = [int(s) for s in args.shards.split(",")]
    print(f"seed {args.seed}, {args.start} to {args.end}, big day {args.big_day or 'none'}, shards {shards}", flush=True)
    with multiprocessing.Pool(len(shards)) as p:
        for line in p.starmap(one_shard, [(args, s) for s in shards]):
            print(line, flush=True)


if __name__ == "__main__":
    main()
