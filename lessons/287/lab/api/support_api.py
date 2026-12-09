"""The support API the company already has. Python's standard library only.

    python3 api/support_api.py [--port 8700] [--amount-field amount_cents]

    GET  /orders?email=<address>      a buyer's orders
    GET  /orders/<id>                 one order
    POST /orders/<id>/refund          {"amount_cents": 4500, "reason": "charged twice"}   pay an order back
    POST /orders/<id>/resend-ticket   send the ticket of a paid order again
    GET  /help/search?q=<question>    the three closest help articles

Every request carries  Authorization: Bearer <key>,  and the key is the value of SUPPORT_API_KEY.
The data is the same at every start (seed.json and articles.json). Every name in it is made up.

--amount-field renames one field of the refund request. Step 3 of the lab starts the API again with
--amount-field amount: the API team renamed the field, and every caller that still sends the old name is refused.
"""
import argparse
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).parent
SEED = json.loads((HERE / "seed.json").read_text())
ARTICLES = json.loads((HERE / "articles.json").read_text())
EVENTS = {e["id"]: e for e in SEED["events"]}
ORDERS = {o["id"]: dict(o) for o in SEED["orders"]}
LOCK = threading.Lock()
KEY = os.environ.get("SUPPORT_API_KEY", "lab-key")
AMOUNT_FIELD = "amount_cents"
NAME = os.environ.get("COPY_NAME", "api")

# Words that say nothing about a question. The search counts the other words.
SMALL_WORDS = set("a an and are at be but by can do for from has have how i in is it my of on or so the this to was "
                  "we what when where why will with you your me not no did does".split())


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in SMALL_WORDS]


def shown(order: dict) -> dict:
    """An order as the API shows it: with the event's name and price."""
    event = EVENTS[order["event"]]
    return {"id": order["id"], "email": order["email"], "event": event["name"], "venue": event["venue"],
            "seat": order["seat"], "status": order["status"], "amount_cents": event["price_cents"],
            "paid_at": order["paid_at"], "ticket_sent": order["ticket_sent"]}


def search(question: str) -> list[dict]:
    """The three articles that share the most words with the question. A word in the title counts twice."""
    asked = set(words(question))
    scored = []
    for article in ARTICLES:
        score = 2 * len(asked & set(words(article["title"]))) + len(asked & set(words(article["body"])))
        if score:
            scored.append((score, article))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return [{"id": a["id"], "title": a["title"], "score": s, "body": a["body"]} for s, a in scored[:3]]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def answer(self, status: int, body: dict):
        data = (json.dumps(body) + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):  # one line per request, on standard error
        sys.stderr.write(f"{NAME}: {self.command} {self.path} -> {args[1]}\n")

    def allowed(self) -> bool:
        if self.headers.get("Authorization") == f"Bearer {KEY}":
            return True
        self.answer(401, {"error": "missing or wrong API key"})
        return False

    def do_GET(self):
        if not self.allowed():
            return
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/orders":
            email = (query.get("email") or [""])[0]
            if not email:
                return self.answer(422, {"error": "missing parameter: email"})
            with LOCK:
                found = [shown(o) for o in ORDERS.values() if o["email"] == email]
            return self.answer(200, {"email": email, "orders": found})
        match = re.fullmatch(r"/orders/(\d+)", url.path)
        if match:
            with LOCK:
                order = ORDERS.get(int(match.group(1)))
                if order is None:
                    return self.answer(404, {"error": "no such order"})
                return self.answer(200, shown(order))
        if url.path == "/help/search":
            question = (query.get("q") or [""])[0]
            if not question:
                return self.answer(422, {"error": "missing parameter: q"})
            return self.answer(200, {"question": question, "results": search(question)})
        self.answer(404, {"error": "no such path"})

    def do_POST(self):
        if not self.allowed():
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            return self.answer(400, {"error": "the body is not JSON"})
        if not isinstance(body, dict):
            return self.answer(400, {"error": "the body is not a JSON object"})
        url = urlparse(self.path)
        match = re.fullmatch(r"/orders/(\d+)/(refund|resend-ticket)", url.path)
        if not match:
            return self.answer(404, {"error": "no such path"})
        order_id, action = int(match.group(1)), match.group(2)
        with LOCK:
            order = ORDERS.get(order_id)
            if order is None:
                return self.answer(404, {"error": "no such order"})
            price = EVENTS[order["event"]]["price_cents"]
            if action == "resend-ticket":
                if order["status"] != "paid":
                    return self.answer(409, {"error": f"the order is {order['status']}, not paid"})
                order["ticket_sent"] = True
                return self.answer(202, {"queued": True, "order_id": order_id, "to": order["email"]})
            if AMOUNT_FIELD not in body:
                return self.answer(422, {"error": f"missing field: {AMOUNT_FIELD}"})
            amount = body[AMOUNT_FIELD]
            if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
                return self.answer(422, {"error": f"{AMOUNT_FIELD} must be a whole number of cents above 0"})
            if order["status"] != "paid":
                return self.answer(409, {"error": f"the order is {order['status']}, not paid"})
            if amount > price:
                return self.answer(422, {"error": f"the order was {price} cents; cannot pay back {amount}"})
            order["status"] = "refunded"
            return self.answer(200, {"refunded": True, "order_id": order_id, AMOUNT_FIELD: amount,
                                     "refund_id": f"re_{order_id}", "reason": body.get("reason", "")})


def main():
    global AMOUNT_FIELD
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--port", type=int, default=8700)
    parser.add_argument("--amount-field", default="amount_cents")
    args = parser.parse_args()
    AMOUNT_FIELD = args.amount_field
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    sys.stderr.write(f"{NAME}: the support API listens on http://127.0.0.1:{args.port} "
                     f"(the refund's amount field is \"{AMOUNT_FIELD}\")\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
