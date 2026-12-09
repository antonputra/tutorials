"""The fraud team's agent, the direct way. Python's standard library only.

    python3 direct/fraud_agent.py [--wire] "Check leo.fischer@example.com."

Another team wrote it, with another model provider's format: Anthropic's Messages API.
It holds copy 2 of the tool descriptions, in its own words, and copy 2 of the code that calls the support API.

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
RULES = ("You are the fraud team's agent at a ticket seller. When a buyer has two paid orders for the same event "
         "less than two minutes apart, the second one is a double charge: pay it back in full. Amounts are in cents. "
         "Then report what you did in two short sentences.")

# Copy 2 of the tool descriptions, in the format of Anthropic's Messages API.
TOOLS = [
    {"name": "find_orders",
     "description": "List a buyer's orders by email address, with status, amount in cents and payment time.",
     "input_schema": {"type": "object", "properties": {"email": {"type": "string"}}, "required": ["email"]}},
    {"name": "refund_order",
     "description": "Pay an order back to the buyer's card.",
     "input_schema": {"type": "object",
                      "properties": {"order_id": {"type": "integer"},
                                     "amount_cents": {"type": "integer", "description": "The amount to pay back, in cents"},
                                     "reason": {"type": "string"}},
                      "required": ["order_id", "amount_cents", "reason"]}},
]


def http(method: str, url: str, body: dict | None, headers: dict) -> tuple[int, dict]:
    request = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"} | headers)
    try:
        with urllib.request.urlopen(request, timeout=600) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as refused:
        return refused.code, json.load(refused)


# Copy 2 of the code that calls the support API.
def run(name: str, args: dict) -> dict:
    if name == "find_orders":
        method, path, body = "GET", "/orders?email=" + urllib.parse.quote(args["email"]), None
    elif name == "refund_order":
        method, path = "POST", f"/orders/{args['order_id']}/refund"
        body = {"amount_cents": args["amount_cents"], "reason": args["reason"]}
    else:
        return {"error": f"no such tool: {name}"}
    print(f"  → API    {method} {path}" + (f" {json.dumps(body)}" if body else ""))
    status, answer = http(method, API + path, body, {"Authorization": f"Bearer {KEY}"})
    print(f"  ← API    {status} {json.dumps(answer)[:150]}")
    return answer


def main():
    wire = "--wire" in sys.argv
    question = [word for word in sys.argv[1:] if word != "--wire"][-1]
    messages = [{"role": "user", "content": question}]
    for _ in range(8):
        body = {"model": MODEL, "max_tokens": 2048, "system": RULES, "messages": messages, "tools": TOOLS}
        print(f"→ model  POST /v1/messages: {len(TOOLS)} tool descriptions and {len(messages)} messages")
        if wire:
            print(json.dumps(body, indent=2))
        status, answer = http("POST", MODEL_URL + "/v1/messages", body, {"x-api-key": "local", "anthropic-version": "2023-06-01"})
        if wire:
            print(json.dumps(answer.get("content", answer), indent=2))
        calls = [block for block in answer.get("content", []) if block["type"] == "tool_use"]
        if not calls:
            print("← model  " + (" ".join(b["text"] for b in answer.get("content", []) if b["type"] == "text") or json.dumps(answer)))
            return
        results = []
        for call in calls:
            print(f"← model  {call['name']} {json.dumps(call['input'])}")
            try:
                result = run(call["name"], call["input"])
            except KeyError as missing:
                result = {"error": f"missing argument: {missing}"}
            results.append({"type": "tool_result", "tool_use_id": call["id"], "content": json.dumps(result)})
        messages += [{"role": "assistant", "content": answer["content"]}, {"role": "user", "content": results}]
    print("the agent stopped after 8 requests")


if __name__ == "__main__":
    main()
