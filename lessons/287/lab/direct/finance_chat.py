"""The finance team's chat app, the direct way. Python's standard library only.

    python3 direct/finance_chat.py [--wire] "How much did priya.nair@example.com pay us in total?"

A third team wrote it. It runs a local model and talks to it in Ollama's own format (/api/chat).
It holds copy 3 of the tool descriptions and copy 3 of the code that calls the support API.

--wire prints the whole request and every whole answer, as JSON.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

MODEL_URL = os.environ.get("MODEL_URL", "http://127.0.0.1:11434")
MODEL = os.environ.get("MODEL", "mimo-v2.6:9b-q4_K_M")
API = os.environ.get("SUPPORT_API_URL", "http://127.0.0.1:8700")
KEY = os.environ.get("SUPPORT_API_KEY", "lab-key")
RULES = ("You answer the finance team's questions about ticket orders, and you pay orders back when they ask. "
         "Amounts are in cents; say them in dollars. Answer in one or two short sentences.")

# Copy 3 of the tool descriptions, in Ollama's own format.
TOOLS = [
    {"type": "function", "function": {
        "name": "find_orders",
        "description": "Get all orders for one email address. Each has a status (paid, failed, refunded) and amount_cents.",
        "parameters": {"type": "object", "properties": {"email": {"type": "string"}}, "required": ["email"]}}},
    {"type": "function", "function": {
        "name": "refund_order",
        "description": "Refund one order. amount_cents is the amount in cents.",
        "parameters": {"type": "object",
                       "properties": {"order_id": {"type": "integer"}, "amount_cents": {"type": "integer"},
                                      "reason": {"type": "string"}},
                       "required": ["order_id", "amount_cents", "reason"]}}},
]


def call_json(url: str, payload: dict | None = None, token: str | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"} | ({"Authorization": f"Bearer {token}"} if token else {})
    request = urllib.request.Request(url, data=None if payload is None else json.dumps(payload).encode(), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=600) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as refused:
        return refused.code, json.load(refused)


# Copy 3 of the code that calls the support API.
def find_orders(email: str) -> dict:
    print(f"  → API    GET /orders?email={email}")
    status, answer = call_json(f"{API}/orders?email={urllib.parse.quote(email)}", token=KEY)
    print(f"  ← API    {status} {json.dumps(answer)[:150]}")
    return answer


def refund_order(order_id: int, amount_cents: int, reason: str) -> dict:
    payload = {"amount_cents": amount_cents, "reason": reason}
    print(f"  → API    POST /orders/{order_id}/refund {json.dumps(payload)}")
    status, answer = call_json(f"{API}/orders/{order_id}/refund", payload, token=KEY)
    print(f"  ← API    {status} {json.dumps(answer)[:150]}")
    return answer


def main():
    wire = "--wire" in sys.argv
    question = [word for word in sys.argv[1:] if word != "--wire"][-1]
    messages = [{"role": "system", "content": RULES}, {"role": "user", "content": question}]
    for _ in range(8):
        body = {"model": MODEL, "stream": False, "messages": messages, "tools": TOOLS}
        print(f"→ model  POST /api/chat: {len(TOOLS)} tool descriptions and {len(messages)} messages")
        if wire:
            print(json.dumps(body, indent=2))
        status, answer = call_json(MODEL_URL + "/api/chat", body)
        message = answer.get("message", {})
        if wire:
            print(json.dumps(message or answer, indent=2))
        if not message.get("tool_calls"):
            print("← model  " + (message.get("content") or json.dumps(answer)))
            return
        messages.append(message)
        for call in message["tool_calls"]:
            name, args = call["function"]["name"], call["function"]["arguments"]
            print(f"← model  {name} {json.dumps(args)}")
            try:
                result = {"find_orders": find_orders, "refund_order": refund_order}[name](**args)
            except (KeyError, TypeError) as wrong:
                result = {"error": f"the app could not run this call: {wrong}"}
            messages.append({"role": "tool", "tool_name": name, "content": json.dumps(result)})
    print("the app stopped after 8 requests")


if __name__ == "__main__":
    main()
