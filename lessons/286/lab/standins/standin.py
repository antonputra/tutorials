"""Stand-ins for the two outside companies a ticket seller depends on: the card company and the email company.

They are not real services. The card stand-in approves every card. The email stand-in delivers nothing:
it writes one line for every email it takes, and it can be told to have a bad minute.

Run one with: ROLE=payments uvicorn standin:app --port 9001      (or ROLE=mail on port 9002)
"""
import asyncio
import base64
import os
import pathlib
import time
from collections import Counter

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

ROLE = os.environ.get("ROLE", "payments")
CHARGE_SECONDS = float(os.environ.get("CHARGE_SECONDS", "0.03"))   # a card company takes a moment
SEND_SECONDS = float(os.environ.get("SEND_SECONDS", "0.02"))
SLOW_SECONDS = float(os.environ.get("SLOW_SECONDS", "3"))
OUT_DIR = os.environ.get("OUT_DIR", "")                           # keep the last tickets here, to open them

app = FastAPI(title=f"stand-in: {ROLE}")
charges: dict[str, dict] = {}
charged_cents = 0
refunds = 0
sent: Counter = Counter()
keys: set[str] = set()
mode = {"name": "ok", "until": 0.0}


def now_mode() -> str:
    if mode["name"] != "ok" and time.time() >= mode["until"]:
        mode["name"] = "ok"
        print("mail: back to normal", flush=True)
    return mode["name"]


@app.post("/charges")
async def charge(request: Request):
    global charged_cents
    body = await request.json()
    key = request.headers.get("idempotency-key") or f"none-{len(charges)}"
    if key in charges:                       # the same charge asked twice: answer once
        return charges[key]
    await asyncio.sleep(CHARGE_SECONDS)
    charge_id = f"ch_{len(charges) + 1:06d}"
    charges[key] = {"charge": charge_id}
    charged_cents += body["amount_cents"]
    print(f"charged ${body['amount_cents'] / 100:.2f} order={body['order']} card={body['card']} charge={charge_id}",
          flush=True)
    return charges[key]


@app.post("/refunds")
async def refund(request: Request):
    global refunds
    body = await request.json()
    refunds += 1
    print(f"refunded order={body['order']} charge={body['charge']}", flush=True)
    return {"refunded": True}


@app.post("/send")
async def send(request: Request):
    body = await request.json()
    state = now_mode()
    if state == "down":
        return JSONResponse({"error": "service unavailable"}, status_code=503)
    if state == "slow":                      # slow is not down: the email still goes out, the answer comes late
        await asyncio.sleep(SLOW_SECONDS)
    else:
        await asyncio.sleep(SEND_SECONDS)
    key = request.headers.get("idempotency-key")
    if key:
        if key in keys:                      # the same email asked twice: sent once
            return {"sent": True, "duplicate_of": key}
        keys.add(key)
    sent[body["order"]] += 1
    print(f"sent ticket order={body['order']} to={body['to']} copy={sent[body['order']]}", flush=True)
    if OUT_DIR and body.get("pdf"):
        pathlib.Path(OUT_DIR).mkdir(parents=True, exist_ok=True)
        pathlib.Path(OUT_DIR, f"ticket-{body['order']}.pdf").write_bytes(base64.b64decode(body["pdf"]))
        old = sorted(pathlib.Path(OUT_DIR).glob("ticket-*.pdf"), key=lambda p: p.stat().st_mtime)[:-20]
        for path in old:
            path.unlink()
    return {"sent": True}


@app.post("/mode")
async def set_mode(request: Request):
    """The email company has a bad minute: {"mode": "down" or "slow", "seconds": 60}."""
    body = await request.json()
    mode["name"] = body.get("mode", "ok")
    mode["until"] = time.time() + float(body.get("seconds", 60))
    print(f"mail: {mode['name']} for {body.get('seconds', 60)} seconds", flush=True)
    return {"mode": mode["name"]}


@app.get("/stats")
async def stats():
    if ROLE == "payments":
        return {"role": ROLE, "charges": len(charges), "charged": f"${charged_cents / 100:,.2f}", "refunds": refunds}
    twice = {order: n for order, n in sent.items() if n > 1}
    return {
        "role": ROLE,
        "mode": now_mode(),
        "emails": sum(sent.values()),
        "orders": len(sent),
        "orders_with_more_than_one": len(twice),
        "most_for_one_order": max(sent.values(), default=0),
    }


@app.post("/reset")
async def reset():
    global charged_cents, refunds
    charges.clear()
    refunds = 0
    sent.clear()
    keys.clear()
    charged_cents = 0
    mode["name"] = "ok"
    return {"reset": True}
