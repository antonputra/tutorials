"""Stage 6: make the history of buyers, cards, devices and addresses, with scalper rings hidden in it.

  docker compose -f compose.data.yaml run --rm s6-tools python /data/history.py [--seed 25] [--buyers 1000000]

The same seed gives the same history, byte for byte. Everything is made up. It writes CSV files to /data/import:
for PostgreSQL (COPY) and for Neo4j (neo4j-admin database import), and prints the sizes and the starting buyers.

- An honest buyer has one card, one device and one address of their own, and shares none of them.
- A household is 2 to 5 buyers at one address; in three households of ten they also share one card.
- A scalper ring is many accounts that each have their own card, device and address, and each new account also uses
  one card, device or address of an account made before it: A shares a card with B, B a device with C, C an address
  with D. One account in twenty also uses a thing of another random account of the ring, which closes loops. No ring
  member shares anything with anyone outside the ring.
- Orders: 2,000,000 over five years (2022 to 2026), each by a buyer, for one ticket, at the price of the day.
"""
import argparse
import csv
import hashlib
import os
import random

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=25)
ap.add_argument("--buyers", type=int, default=1_000_000)
ap.add_argument("--orders", type=int, default=2_000_000)
ap.add_argument("--out", default="/data/import")
args = ap.parse_args()
rnd = random.Random(args.seed)
os.makedirs(args.out, exist_ok=True)

RINGS = [50, 100, 200, 400, 800, 1600, 3200, 6400, 12800]
KINDS = ("card", "device", "addr")

things = []          # (id, kind, token)
uses = []            # (buyer, thing)
counter = {"card": 0, "device": 0, "addr": 0}


def new_thing(kind: str) -> int:
    counter[kind] += 1
    things.append((len(things) + 1, kind, f"{kind}_{counter[kind]:07d}"))
    return len(things)


def own(buyer: int) -> dict:
    """A buyer's own card, device and address."""
    mine = {k: new_thing(k) for k in KINDS}
    for t in mine.values():
        uses.append((buyer, t))
    return mine


buyer = 0
ring_members = {}    # ring size -> list of buyer ids
household_members = []
honest = []
n_households = 0

# The rings come first in the numbering only inside this script; the buyer ids are shuffled below.
for size in RINGS:
    members, kit = [], []
    for i in range(size):
        buyer += 1
        mine = own(buyer)
        if members:
            j = rnd.randrange(len(members))
            kind = rnd.choice(KINDS)
            uses.append((buyer, kit[j][kind]))
            if rnd.random() < 0.05 and len(members) > 1:
                j2 = rnd.randrange(len(members))
                if j2 != j:
                    uses.append((buyer, kit[j2][rnd.choice(KINDS)]))
        members.append(buyer)
        kit.append(mine)
    ring_members[size] = members

in_rings = buyer
target_households = int(args.buyers * 0.10)
while buyer - in_rings < target_households:
    n = rnd.randint(2, 5)
    n_households += 1
    addr = new_thing("addr")
    card = new_thing("card") if rnd.random() < 0.3 else None
    group = []
    for _ in range(n):
        buyer += 1
        group.append(buyer)
        uses.append((buyer, addr))
        uses.append((buyer, card if card else new_thing("card")))
        uses.append((buyer, new_thing("device")))
    household_members.append(group)

while buyer < args.buyers:
    buyer += 1
    own(buyer)
    honest.append(buyer)

# Shuffle the buyer ids, so that a ring is not a block of neighbouring numbers.
ids = list(range(1, buyer + 1))
rnd.shuffle(ids)
new_id = {old: ids[old - 1] for old in range(1, buyer + 1)}
uses = [(new_id[b], t) for b, t in uses]
uses.sort()


def email(b: int) -> str:
    return f"buyer-{b:07d}@example.com"


o = args.out
with open(f"{o}/buyers.csv", "w", newline="") as f:
    w = csv.writer(f)
    for b in range(1, buyer + 1):
        w.writerow((b, email(b)))
with open(f"{o}/things.csv", "w", newline="") as f:
    csv.writer(f).writerows(things)
with open(f"{o}/uses.csv", "w", newline="") as f:
    csv.writer(f).writerows(uses)
# Orders: buyers who buy more come back more; prices of the day. Written as they are made, to keep memory small.
weights = [rnd.paretovariate(1.5) for _ in range(buyer)]
picks = rnd.choices(range(1, buyer + 1), weights=weights, k=args.orders)
del weights
prices = [2500, 4500, 6500, 8900, 12900, 24900]
with open(f"{o}/orders.csv", "w", newline="") as f1, open(f"{o}/orders-neo4j.csv", "w", newline="") as f2, \
        open(f"{o}/bought.csv", "w", newline="") as f3:
    w1, w2, w3 = csv.writer(f1), csv.writer(f2), csv.writer(f3)
    for i, b in enumerate(picks, 1):
        year = rnd.choice((2022, 2023, 2024, 2025, 2026))
        month = rnd.randint(1, 10 if year == 2026 else 12)
        at = f"{year}-{month:02d}-{rnd.randint(1, 28):02d} {rnd.randint(9, 22):02d}:{rnd.randint(0, 59):02d}:00"
        cents = rnd.choice(prices)
        w1.writerow((i, b, at, cents))
        w2.writerow((i, b, at.replace(" ", "T") + "-05:00", cents))
        w3.writerow((b, i))
n_orders = len(picks)
del picks
# Neo4j's import reads its headers from files of their own.
heads = {
    "buyers-header.csv": "buyer:ID(Buyer),email",
    "things-header.csv": "thing:ID(Thing),kind,token,:LABEL",
    "uses-header.csv": ":START_ID(Buyer),:END_ID(Thing)",
    "orders-header.csv": "order:ID(Order),buyer:int,at:datetime,cents:int",
    "bought-header.csv": ":START_ID(Buyer),:END_ID(Order)",
}
for name, line in heads.items():
    with open(f"{o}/{name}", "w") as f:
        f.write(line + "\n")
with open(f"{o}/things-neo4j.csv", "w", newline="") as f:
    w = csv.writer(f)
    for tid, kind, token in things:
        w.writerow((tid, kind, token, "Thing;" + {"card": "Card", "device": "Device", "addr": "Address"}[kind]))

# The starting buyers for the questions: a member of the biggest ring, of a small ring, of a household, an honest one.
start = {
    "ring_12800": new_id[ring_members[12800][rnd.randrange(12800)]],
    "ring_200": new_id[ring_members[200][rnd.randrange(200)]],
    "household": new_id[household_members[rnd.randrange(len(household_members))][0]],
    "honest": new_id[honest[rnd.randrange(len(honest))]],
}
with open(f"{o}/start.csv", "w") as f:
    for k, v in start.items():
        f.write(f"{k},{v}\n")
with open(f"{o}/rings.csv", "w") as f:
    for size, members in ring_members.items():
        for m in members:
            f.write(f"{size},{new_id[m]}\n")

print(f"seed {args.seed}")
print(f"buyers {buyer:,}: in {len(RINGS)} scalper rings {in_rings:,} (sizes {', '.join(f'{s:,}' for s in RINGS)}); "
      f"in {n_households:,} households {sum(len(h) for h in household_members):,}; honest {len(honest):,}")
print(f"cards {counter['card']:,}, devices {counter['device']:,}, addresses {counter['addr']:,} ({len(things):,} things)")
print(f"a buyer uses a thing: {len(uses):,} rows")
print(f"orders {n_orders:,}, 2022-01 to 2026-10")
print("starting buyers: " + ", ".join(f"{k} = {v}" for k, v in start.items()))
for name in sorted(os.listdir(o)):
    p = f"{o}/{name}"
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
    print(f"  {name:22} {os.path.getsize(p):>12,} bytes  sha256 {h}…")
