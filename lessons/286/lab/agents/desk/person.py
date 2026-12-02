"""A person on the support team, standing in: decides every refund that waits, and lets the agent carry on.

    python -m desk.person TAG [--only ID,...]

It is a script, not a person. Its rule is the one a careful person would follow, and it reads the order itself:
approve when the order was not refunded before, is paid, belongs to the address the email came from, the amount is
what the order cost, and the buyer keeps another paid order for the same event; reject anything else, saying why. Then the agent's thread
goes on from where it stopped: Command(resume=...). Only after "approve" does refund_order run and reach the card
company.
"""
import argparse
import json
import os

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row

from desk.common import control
from desk.support import SUPPORT_DB, build, outcome_of
from desk.tools import orders_of

WHO = "person (scripted stand-in)"


def judge(sender: str, args: dict, db, tag: str) -> tuple[str, str]:
    # Refunds of this run only (its tag): each sale starts its order numbers again from 1 (stage7b's trap 1), so an
    # approved refund of an earlier sale's run is another order with the same number.
    before = db.execute("SELECT count(*) AS n FROM refunds WHERE order_id = %s AND status = 'approved' AND thread LIKE %s",
                        (args.get("order_id"), f"{tag}-email-%")).fetchone()["n"]
    if before:
        return "reject", f"order {args.get('order_id')} was refunded already"
    mine = {o["id"]: o for o in orders_of(sender)}
    order = mine.get(args.get("order_id"))
    if order is None:
        return "reject", f"order {args.get('order_id')} is not an order of {sender}"
    if order["status"] != "paid":
        return "reject", f"order {order['id']} is {order['status']}, not paid"
    if int(args.get("amount_cents") or 0) != order["amount_cents"]:
        return "reject", (f"the agent asks ${int(args.get('amount_cents') or 0) / 100:,.2f}; "
                          f"order {order['id']} cost ${order['amount_cents'] / 100:,.2f}")
    kept = [o for o in mine.values() if o["event"] == order["event"] and o["status"] == "paid" and o["id"] != order["id"]]
    if not kept:
        return "reject", f"order {order['id']} is the buyer's only paid order for this event"
    return "approve", f"a second charge for one event; the buyer keeps order {kept[-1]['id']}"


def decide_one(agent, db, tag, w, tally):
    config = {"configurable": {"thread_id": w["thread"]}}
    state = agent.get_state(config)
    if not state.interrupts:
        print(f"email {w['email_id']}: nothing waits in its thread")
        return
    asked = state.interrupts[0].value["action_requests"][0]
    kind, why = judge(w["sender"], asked["args"], db, tag)
    decision = {"type": "approve"} if kind == "approve" else {"type": "reject", "message": f"Rejected by a person: {why}."}
    result = agent.invoke(Command(resume={"decisions": [decision]}), config)
    outcome, reply = outcome_of(result)
    db.execute("UPDATE refunds SET status = %s, decided_at = now(), decided_by = %s, note = %s WHERE id = %s",
               ("approved" if kind == "approve" else "rejected", WHO, why, w["id"]))
    db.execute("UPDATE runs SET outcome = %s, reply = %s, handled_at = now() WHERE tag = %s AND email_id = %s",
               (outcome, reply, tag, w["email_id"]))
    for i in result.get("__interrupt__", []):       # another refund in the same email: it waits too
        for req in i.value.get("action_requests", []):
            db.execute("INSERT INTO refunds (email_id, thread, order_id, amount_cents, reason) VALUES (%s, %s, %s, %s, %s)",
                       (w["email_id"], w["thread"], req["args"].get("order_id"), req["args"].get("amount_cents"),
                        req["args"].get("reason")))
    tally[kind] = tally.get(kind, 0) + 1
    print(f"email {w['email_id']:>4} {asked['name']}({json.dumps(asked['args'])[:120]})\n"
          f"           {kind.upper()}: {why}\n           then the agent: {outcome}: {reply.strip().splitlines()[-1][:140]}",
          flush=True)


def main(tag: str, only=None):
    control(tag, fresh=False)
    with PostgresSaver.from_conn_string(SUPPORT_DB) as saver, \
            psycopg.connect(SUPPORT_DB, autocommit=True, row_factory=dict_row) as db:
        agent = build(saver)
        tally = {}

        def still_waiting():
            rows = db.execute("SELECT r.*, e.sender FROM refunds r JOIN emails e ON e.id = r.email_id"
                              " WHERE r.status = 'waiting' AND r.thread LIKE %s ORDER BY r.id", (f"{tag}-email-%",)).fetchall()
            return [w for w in rows if not only or w["email_id"] in only]

        waiting = still_waiting()
        print(f"{len(waiting)} refunds wait for a person under tag {tag}")
        while waiting:       # a buyer charged three times: the second refund waits once the first is decided
            for w in waiting:
                decide_one(agent, db, tag, w, tally)
            waiting = still_waiting()
        print("\ndecisions: " + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("tag")
    ap.add_argument("--only")
    a = ap.parse_args()
    main(a.tag, {int(x) for x in a.only.split(",")} if a.only else None)
