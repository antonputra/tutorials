"""Stage 6: put the three event pages into the document database, and the two more events into Postgres.

  docker compose -f compose.data.yaml run --rm s6-tools python /data/pages_load.py
"""
import os
import pathlib

import psycopg
from pymongo import MongoClient

from pages import PAGES

with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as pg:
    pg.execute(pathlib.Path("/data/more-events.sql").read_text())
    rows = pg.execute("SELECT id, name, seats FROM events WHERE id IN (3, 10, 11) ORDER BY id").fetchall()
    print("Postgres keeps the events and their seats:")
    for row in rows:
        print(f"  event {row[0]}: {row[1]}, {row[2]:,} seats")

db = MongoClient(os.environ["MONGO_URL"]).tickets
db.pages.drop()
db.pages.insert_many([dict(p) for p in PAGES])
db.pages.create_index("event", unique=True)
print(f"MongoDB keeps the pages: {db.pages.count_documents({})} documents in tickets.pages, an index on 'event'")
