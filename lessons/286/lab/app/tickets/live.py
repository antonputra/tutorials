"""Seats left, live: the event page counts down without a reload.

This is the small change made ten minutes before a sale. It uses a part of FastAPI that
only newer versions have, so it runs on the laptop and fails on a server with an older FastAPI.
"""
import asyncio

from fastapi import APIRouter
from fastapi.sse import EventSourceResponse

from . import store

router = APIRouter()


@router.get("/events/{event_id}/live", response_class=EventSourceResponse)
async def live(event_id: int):
    """One line a second: how many seats are still free."""
    while True:
        seats = await store.seat_map(event_id)
        yield {"free": seats.count("f")}
        await asyncio.sleep(1)
