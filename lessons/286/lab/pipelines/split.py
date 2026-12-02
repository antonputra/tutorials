"""The one place where stage 5 says how the orders are split over the four shards.

It follows the app's own split (app/tickets/store.py, home()): an event's number picks its database, event % 4,
and an order's number says the same, because shard k counts its orders k + 1, k + 1 + 4, k + 1 + 8 ...
Change it here if the app's split changes; the history's maker and the nightly steps read it from here.
"""
import os

# The shards, in order: shard k is the k-th address. Stage 5's own four databases unless PIPE_SHARDS says others.
SHARDS = [h.strip() for h in os.environ.get("PIPE_SHARDS", "p-shard0,p-shard1,p-shard2,p-shard3").split(",") if h.strip()]


def shard_of(event_id: int) -> int:
    """The shard that holds an event's seats and orders."""
    return event_id % len(SHARDS)


def shard_of_order(order_id: int) -> int:
    """The shard that holds an order, from its number alone."""
    return (order_id - 1) % len(SHARDS)


def url(shard: int) -> str:
    return f"postgresql://tickets@{SHARDS[shard]}/tickets"
