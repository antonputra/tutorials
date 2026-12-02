"""Stage 7's stand-ins: the lab's own standin.py, unchanged, with one route replaced for the card company.

The lab's card stand-in pays every refund it is asked for, and has no key for a refund. A real card company
takes a key on a refund too, so that a refund asked twice is paid once. This module imports the lab's
standin.py as it is and replaces only POST /refunds:

  - an Idempotency-Key header: a refund asked again with the same key is answered from memory, not paid again;
  - REFUND_SECONDS: how long a refund takes (default 0.03 s, like a charge). Set it above a caller's timeout and
    the caller gives up while the refund is still being paid: slow is not down;
  - GET /refunds: every refund paid, in order, so a capture can count them per order.

Everything else (charges, the email company, /stats, /reset, /mode) is the lab's standin.py.
Run: ROLE=payments uvicorn cardco:app --port 9000
"""
import asyncio
import os
import time

from fastapi import Request

import standin
from standin import app

REFUND_SECONDS = float(os.environ.get("REFUND_SECONDS", "0.03"))
paid: list[dict] = []                 # every refund paid, in order
answered: dict[str, dict] = {}        # key -> the answer already given

# Take the lab's /refunds route out; ours goes in its place.
app.router.routes[:] = [r for r in app.router.routes if getattr(r, "path", None) != "/refunds"]


@app.post("/refunds")
async def refund(request: Request):
    body = await request.json()
    key = request.headers.get("idempotency-key")
    if key and key in answered:                       # the same refund asked again: answer once, pay once
        print(f"refund asked again with key={key}: not paid again", flush=True)
        return answered[key] | {"repeat": True}
    if key:
        answered[key] = {"refund": f"re_pending_{len(answered) + 1:06d}"}  # claimed before the slow part
    await asyncio.sleep(REFUND_SECONDS)
    refund_id = f"re_{len(paid) + 1:06d}"
    paid.append({"refund": refund_id, "order": body.get("order"), "charge": body.get("charge"),
                 "amount_cents": body.get("amount_cents"), "key": key, "at": time.strftime("%H:%M:%S")})
    standin.refunds += 1
    print(f"refunded ${int(body.get('amount_cents') or 0) / 100:.2f} order={body.get('order')} "
          f"charge={body.get('charge')} refund={refund_id} key={key}", flush=True)
    answer = {"refunded": True, "refund": refund_id}
    if key:
        answered[key] = answer
    return answer


@app.get("/refunds")
async def list_refunds():
    return {"refunds": paid}


@app.post("/refunds/reset")
async def reset_refunds():
    paid.clear()
    answered.clear()
    standin.refunds = 0
    return {"reset": True}
