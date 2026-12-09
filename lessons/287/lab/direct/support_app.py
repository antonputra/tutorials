"""The support team's app, the direct way. Python's standard library only.

    python3 direct/support_app.py [--wire] "Dana Whitfield (dana.whitfield@example.com) says she was charged twice."

It talks to its model in the format of OpenAI's Responses API. Two things in this file are copies that
the other teams' apps also hold, each in its own format:

    TOOLS   what the model is told about the support API's jobs
    RUN     the code that calls the support API when the model asks for a job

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
RULES = ("You work for the support team of a ticket seller. Use the tools to look things up and to act. "
         + ("" if os.environ.get("NO_REFUND_RULE") else "Pay an order back only when the buyer was charged twice. ")
         + "Amounts are in cents. Answer in two or three short sentences.")

# Copy 1 of the tool descriptions, in the format of OpenAI's Responses API.
TOOLS = [
    {"type": "function", "name": "find_orders",
     "description": "Find every order made with this email address: the event, the seat, the status "
                    "(paid, failed or refunded), the amount in cents, when it was paid, and whether the ticket was sent.",
     "parameters": {"type": "object",
                    "properties": {"email": {"type": "string", "description": "The buyer's email address"}},
                    "required": ["email"]}},
    {"type": "function", "name": "resend_ticket",
     "description": "Send the ticket of a paid order again, to the email address on the order.",
     "parameters": {"type": "object",
                    "properties": {"order_id": {"type": "integer", "description": "The order's number"}},
                    "required": ["order_id"]}},
    {"type": "function", "name": "refund_order",
     "description": "Pay back an order to the buyer's card. Give the order's number, the amount in cents and the reason.",
     "parameters": {"type": "object",
                    "properties": {"order_id": {"type": "integer", "description": "The order's number"},
                                   "amount_cents": {"type": "integer", "description": "How much to pay back, in cents"},
                                   "reason": {"type": "string", "description": "Why the order is paid back"}},
                    "required": ["order_id", "amount_cents", "reason"]}},
    {"type": "function", "name": "search_help",
     "description": "Search the help articles for this question. Returns the three closest articles, each with a score.",
     "parameters": {"type": "object",
                    "properties": {"question": {"type": "string", "description": "The question, in plain words"}},
                    "required": ["question"]}},
]


def post(url: str, body: dict, headers: dict) -> tuple[int, dict]:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"} | headers)
    try:
        with urllib.request.urlopen(request, timeout=600) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as refused:
        return refused.code, json.load(refused)


def api(method: str, path: str, body: dict | None = None) -> dict:
    """One call to the support API, with this app's own key."""
    print(f"  → API    {method} {path}" + (f" {json.dumps(body)}" if body else ""))
    if method == "POST":
        status, answer = post(API + path, body, {"Authorization": f"Bearer {KEY}"})
    else:
        request = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {KEY}"})
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                status, answer = reply.status, json.load(reply)
        except urllib.error.HTTPError as refused:
            status, answer = refused.code, json.load(refused)
    print(f"  ← API    {status} {json.dumps(answer)[:150]}")
    return answer


# Copy 1 of the code that calls the support API.
RUN = {
    "find_orders": lambda email: api("GET", "/orders?email=" + urllib.parse.quote(email)),
    "resend_ticket": lambda order_id: api("POST", f"/orders/{order_id}/resend-ticket", {}),
    "refund_order": lambda order_id, amount_cents, reason:
        api("POST", f"/orders/{order_id}/refund", {"amount_cents": amount_cents, "reason": reason}),
    "search_help": lambda question: api("GET", "/help/search?q=" + urllib.parse.quote(question)),
}


def main():
    wire = "--wire" in sys.argv
    question = [word for word in sys.argv[1:] if word != "--wire"][-1]
    items = [{"role": "user", "content": question}]
    for _ in range(8):
        body = {"model": MODEL, "instructions": RULES, "input": items, "tools": TOOLS}
        print(f"→ model  POST /v1/responses: {len(TOOLS)} tool descriptions and {len(items)} items")
        if wire:
            print(json.dumps(body, indent=2))
        status, answer = post(MODEL_URL + "/v1/responses", body, {})
        if wire:
            print(json.dumps(answer.get("output", answer), indent=2))
        calls = [item for item in answer.get("output", []) if item["type"] == "function_call"]
        if not calls:
            texts = [part["text"] for item in answer.get("output", []) if item["type"] == "message"
                     for part in item["content"] if part["type"] == "output_text"]
            print("← model  " + (" ".join(texts) or json.dumps(answer)))
            print(f"         ({answer['usage']['input_tokens']} tokens in, {answer['usage']['output_tokens']} out, in the last request)")
            return
        for call in calls:
            print(f"← model  {call['name']} {call['arguments']}")
            try:
                result = RUN[call["name"]](**json.loads(call["arguments"]))
            except (KeyError, TypeError, ValueError) as wrong:
                result = {"error": f"the app could not run this call: {wrong}"}
            items += [call, {"type": "function_call_output", "call_id": call["call_id"], "output": json.dumps(result)}]
    print("the app stopped after 8 requests")


if __name__ == "__main__":
    main()
