"""Staged buyers: a few purchases made by hand through the app, during the sale, with tokens stage 6's graph knows.

    python -m desk.staged EVENT NAME=CARD [NAME=CARD ...]

The crowd's buyers have cards no one else used (card_000123), so the fraud team's graph knows none of them. These
few buyers pay with a card that a buyer in stage 6's history used, chosen on purpose: a member of a scalper ring, a
household, an honest buyer. Each one behaves like the crowd's buyer: pick a free seat, hold it, pay; on an error,
wait a second and try again with another seat, until one purchase answers 200. They are labelled "staged-" in
their email address, and every email the agent gets from them is about these purchases.
"""
import random
import sys
import time

import httpx

BASE = "http://ag-app:8000"


def buy(event: int, name: str, card: str, rng: random.Random):
    email = f"staged-{name}@example.com"
    with httpx.Client(base_url=BASE, timeout=10) as http:
        for attempt in range(1, 31):
            seats = http.get(f"/events/{event}/seats").json()["seats"]
            free = [i + 1 for i, s in enumerate(seats) if s == "f"]
            if not free:
                print(f"{email}: sold out")
                return
            seat = rng.choice(free)
            if http.post(f"/events/{event}/hold", json={"seat": seat}).status_code != 200:
                continue
            pay = http.post("/checkout", json={"email": email, "card": card, "device": f"dev_{name}",
                                               "addr": f"addr_{name}"})
            print(f"{time.strftime('%H:%M:%S')} {email} card={card} try {attempt}: seat {seat}: "
                  f"HTTP {pay.status_code} {pay.text[:80]}", flush=True)
            if pay.status_code == 200:
                return
            time.sleep(1)


if __name__ == "__main__":
    event = int(sys.argv[1])
    import threading
    threads = []
    for i, pair in enumerate(sys.argv[2:]):     # each buyer on a thread of its own, as people arrive together
        name, card = pair.split("=")
        threads.append(threading.Thread(target=buy, args=(event, name, card, random.Random(25 + i))))
        threads[-1].start()
    for t in threads:
        t.join()
