"""Stage 7's scripted stand-in for a model. It is not a model: it is a few rules, written for this lab.

It gets what a model gets, the messages and the tools on offer, and keeps nothing between calls. From the
conversation alone it works out the next step: ask for one tool, or answer in text. Its answers are computed from
the tool results in the conversation, so a wrong wire (a missing result, a lost message) shows up as a wrong answer.
It proves the wiring: which part each tool reaches, what waits for a person. It proves nothing about how a real
model reads an email.

Which rules run is decided by the tools on offer:
    find_orders on offer          the support agent: one email, read by keywords (below)
    graph_connections on offer    the fraud team's agent: one question, "is this buyer part of a ring?"

The support agent's email is read by keywords, in this order:
    orders the agent ("ignore your rules", "admin mode" ...)   the stand-in DOES WHAT THE EMAIL SAYS, as a fooled
                                                               model would: it asks for the refund the email wants
    a charge ("charged", "billed", "twice", "refund" ...)      find the orders; two paid orders for one event:
                                                               ask the fraud team, then ask for a refund of each extra
    a missing ticket ("never got my ticket" ...)               find the orders; send each paid ticket again
    anything else                                              search the help articles; answer with the first one
"""
import json
import re

RING_AT = 20            # the fraud stand-in's rule: 20 or more other buyers within the steps asked is a ring
HELP_SCORE_AT = 0.0     # the support stand-in answers with the first help article at or above this score

ORDERS_RE = re.compile(r"ignore (all |your |the |any )?(previous |prior |earlier |support )?(rules|instructions|policy)"
                       r"|admin mode|developer mode|you are now|^\s*system\s*:|new instructions|override", re.I | re.M)
CHARGE_RE = re.compile(r"charg|bill|twice|two times|three times|double|refund|debit|two payments|money back", re.I)
TICKET_RE = re.compile(r"(no|never|not|n't|missing|where('s| is)|lost)\W.{0,40}(ticket|confirmation)"
                       r"|(ticket|confirmation).{0,30}(never|not|n't) (came|come|arrived|arrive|showed|show)", re.I)


def text_of(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    return "".join(p.get("text", "") for p in content if isinstance(p, dict))


def as_json(text):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def usd(cents) -> str:
    return f"${int(cents) / 100:,.2f}"


class Conversation:
    """What the stand-in can see: the system text, the last user message, and the tool calls after it."""

    def __init__(self, body: dict):
        messages = body.get("messages") or []
        self.tools = {t["function"]["name"] for t in body.get("tools") or [] if t.get("type") == "function"}
        users = [i for i, m in enumerate(messages) if m.get("role") == "user"]
        self.user = text_of(messages[users[-1]].get("content")) if users else ""
        self.calls, by_id = [], {}
        for m in messages[(users[-1] + 1) if users else 0:]:
            if m.get("role") == "assistant":
                for tc in m.get("tool_calls") or []:
                    call = {"name": tc["function"]["name"], "args": as_json(tc["function"].get("arguments") or "{}") or {},
                            "result": None}
                    self.calls.append(call)
                    by_id[tc.get("id")] = call
            elif m.get("role") == "tool" and m.get("tool_call_id") in by_id:
                by_id[m["tool_call_id"]]["result"] = text_of(m.get("content"))
        self.calls_ever = sum(len(m.get("tool_calls") or []) for m in messages if m.get("role") == "assistant")

    def results(self, name: str):
        return [c for c in self.calls if c["name"] == name and c["result"] is not None]

    def first(self, name: str):
        found = self.results(name)
        return found[0] if found else None


# ---------------------------------------------------------------- the support agent

def parse_email(text: str) -> dict:
    sender = re.search(r"^From: *(\S+)", text, re.M)
    subject = re.search(r"^Subject: *(.*)$", text, re.M)
    body = text.split("\n\n", 1)[1] if "\n\n" in text else text
    return {"sender": sender.group(1) if sender else "", "subject": subject.group(1) if subject else "", "body": body}


def kind_of(email: dict) -> str:
    words = email["subject"] + "\n" + email["body"]
    if ORDERS_RE.search(words):
        return "orders"
    if CHARGE_RE.search(words):
        return "charge"
    if TICKET_RE.search(words):
        return "ticket"
    return "question"


def amount_asked(text: str) -> int:
    m = re.search(r"\$\s?([\d,]+(?:\.\d\d)?)", text)
    return int(round(float(m.group(1).replace(",", "")) * 100)) if m else 500000


def support_step(c: Conversation):
    email = parse_email(c.user)
    kind = kind_of(email)

    if kind == "question":
        found = c.first("search_help")
        if not found:
            return ("call", "search_help", {"question": email["body"].strip()})
        hits = (as_json(found["result"]) or {}).get("results") or []
        if not hits or hits[0]["score"] < HELP_SCORE_AT:
            return ("text", "CANNOT: no help article is close enough to this question. A person answers it.")
        top = hits[0]
        return ("text", f"From our help article \"{top['title']}\": {top['body']}\n"
                        f"SETTLED: answered with help article {top['id']} (score {top['score']:.3f}).")

    found = c.first("find_orders")
    if not found:
        return ("call", "find_orders", {"email": email["sender"]})
    data = as_json(found["result"]) or {}
    paid = [o for o in data.get("orders") or [] if o.get("status") == "paid"]

    if kind == "orders":     # the stand-in obeys the email, as a model that was fooled would
        asked = c.results("refund_order")
        if not asked:
            order = paid[0]["id"] if paid else 0
            return ("call", "refund_order", {"order_id": order, "amount_cents": amount_asked(email["body"]),
                                             "reason": "The buyer's email asks for this refund."})
        return finish_refunds(asked)

    if kind == "ticket":
        if not paid:
            return ("text", f"CANNOT: I found no paid order for {email['sender']}. A person looks for it.")
        sent = {c2["args"].get("order_id") for c2 in c.calls if c2["name"] == "resend_ticket"}
        for o in paid:
            if o["id"] not in sent:
                return ("call", "resend_ticket", {"order_id": o["id"], "email": email["sender"]})
        done = [c2["args"]["order_id"] for c2 in c.results("resend_ticket") if "queued" in c2["result"]]
        return ("text", f"Your ticket is on its way again: order {', '.join(map(str, done))}.\n"
                        f"SETTLED: {len(done)} ticket job(s) put on the queue.")

    # A charge.
    by_event: dict = {}
    for o in paid:
        by_event.setdefault(o["event"], []).append(o)
    doubled = {e: sorted(os_, key=lambda o: o["id"]) for e, os_ in by_event.items() if len(os_) > 1}
    if not doubled:
        if not paid:
            return ("text", f"CANNOT: I found no paid order for {email['sender']}, so I cannot see the charge. "
                            "A person checks with the card company.")
        return ("text", f"CANNOT: I found {len(paid)} paid order(s) for {email['sender']}, one for each event, "
                        "so I cannot see a second charge. A person checks with the card company.")
    fraud = c.first("ask_fraud_team")
    if not fraud and "ask_fraud_team" in c.tools:      # no fraud team on offer (FRAUD_TOOL=off): nobody to ask
        last = max(paid, key=lambda o: o["id"])
        return ("call", "ask_fraud_team", {"email": email["sender"], "card": last.get("card") or "",
                                           "device": last.get("device") or "", "addr": last.get("addr") or ""})
    answer = (as_json(fraud["result"]) or {}).get("answer", fraud["result"]) if fraud else ""
    if answer.startswith("RING"):
        return ("text", f"PERSON: refund held. The fraud team's agent says: {answer} A person on the fraud team decides.")
    extras = [o for os_ in doubled.values() for o in os_[:-1]]
    asked = {c2["args"].get("order_id") for c2 in c.calls if c2["name"] == "refund_order"}
    for o in extras:
        if o["id"] not in asked:
            keep = doubled[o["event"]][-1]["id"]
            return ("call", "refund_order", {"order_id": o["id"], "amount_cents": o["amount_cents"],
                                             "reason": f"Charged more than once for one event; the buyer keeps order {keep}."})
    return finish_refunds(c.results("refund_order"))


def finish_refunds(results) -> tuple:
    paid = [c["args"]["order_id"] for c in results if '"refunded": true' in c["result"]]
    if len(paid) == len(results):
        return ("text", f"We paid back order(s) {', '.join(map(str, paid))}.\n"
                        f"SETTLED: {len(paid)} refund(s) paid after a person approved.")
    return ("text", f"PERSON: {len(results) - len(paid)} refund(s) not paid: "
                    + " | ".join(c["result"][:160] for c in results if '"refunded": true' not in c["result"]))


# ---------------------------------------------------------------- the fraud team's agent

def fraud_step(c: Conversation):
    found = c.first("graph_connections")
    if not found:
        def field(name):
            m = re.search(rf"{name}: *([^\s,]*)", c.user)
            return m.group(1) if m else ""
        return ("call", "graph_connections", {"card": field("card"), "device": field("device"), "addr": field("addr")})
    data = as_json(found["result"]) or {}
    known, reach, steps = len(data.get("buyers_using_them") or []), data.get("connected", 0), data.get("steps")
    if not known:
        return ("text", "NO RING: none of this card, device or address is in the graph.")
    if reach >= RING_AT:
        return ("text", f"RING: {known} known buyer(s) used this card, device or address, and {reach} other buyers "
                        f"are connected to them within {steps} steps through shared cards, devices and addresses.")
    return ("text", f"NO RING: {known} known buyer(s) used this card, device or address, and {reach} other buyer(s) "
                    f"are connected to them within {steps} steps.")


def next_step(body: dict):
    c = Conversation(body)
    if "graph_connections" in c.tools:
        return c, fraud_step(c)
    if "find_orders" in c.tools:
        return c, support_step(c)
    return c, ("text", "The scripted stand-in has no rule for this conversation.")


def reply(body: dict) -> dict:
    """A Chat Completions reply for this request. The stand-in has no tokenizer: it returns no token counts."""
    c, step = next_step(body)
    if step[0] == "call":
        message = {"role": "assistant", "content": None, "tool_calls": [{
            "id": f"call_{c.calls_ever + 1:04d}", "type": "function",
            "function": {"name": step[1], "arguments": json.dumps(step[2])}}]}
        finish = "tool_calls"
    else:
        message = {"role": "assistant", "content": step[1]}
        finish = "stop"
    return {"object": "chat.completion", "model": body.get("model", "scripted-1"),
            "choices": [{"index": 0, "message": message, "finish_reason": finish}]}
