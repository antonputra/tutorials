"""Stage 6's page server: an event's page, read from the document database in one request.

  GET /pages/{event}         the page, as the document holds it
  GET /pages/{event}/full    the page, and the free seats from Postgres: two databases, two requests
"""
import os
import time

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pymongo import AsyncMongoClient

app = FastAPI(title="stage 6 pages")
pages = AsyncMongoClient(os.environ["MONGO_URL"]).tickets.pages


@app.get("/pages/{event}")
async def page(event: int):
    doc = await pages.find_one({"event": event}, {"_id": 0})
    return doc if doc else JSONResponse({"error": "no_such_page"}, status_code=404)


@app.get("/pages/{event}/full")
async def full(event: int):
    t0 = time.perf_counter()
    doc = await pages.find_one({"event": event}, {"_id": 0})
    t1 = time.perf_counter()
    async with await psycopg.AsyncConnection.connect(os.environ["DATABASE_URL"]) as pg:
        cur = await pg.execute("SELECT count(*) FROM seats WHERE event_id = %s AND status = 'free'", (event,))
        free = (await cur.fetchone())[0]
    t2 = time.perf_counter()
    return {"page": doc, "free_seats": free,
            "asked": {"mongodb_ms": round((t1 - t0) * 1000, 2), "postgres_ms": round((t2 - t1) * 1000, 2)}}
