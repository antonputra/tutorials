"""The A2A conversation with the fraud team's agent, as it goes over the wire: plain HTTP, no A2A library.

    python -m desk.a2a_wire card                       GET the agent card, as served
    python -m desk.a2a_wire ask CARD DEVICE ADDR       SendMessage (return at once), then GetTask until the task ends:
                                                       every request and answer printed, with the A2A-Version header
    python -m desk.a2a_wire versions                   the same SendMessage with no version header, and with 9.9

The support agent's tool (ask_fraud_team in tools.py) does the same with the A2A SDK's client.
"""
import json
import os
import sys
import time
import uuid

import httpx

BASE = os.environ.get("FRAUD_AGENT_URL", "http://ag-fraud:8000")


def show(label, data):
    print(f"{label}:\n{json.dumps(data, indent=2)}\n")


def rpc(method, params, version="1.0", quiet=False):
    body = {"jsonrpc": "2.0", "id": str(uuid.uuid4())[:8], "method": method, "params": params}
    headers = {"Content-Type": "application/json"}
    if version:
        headers["A2A-Version"] = version
    if not quiet:
        print(f"POST {BASE}/a2a  headers {json.dumps({k: v for k, v in headers.items()})}")
        show("request body", body)
    reply = httpx.post(f"{BASE}/a2a", json=body, headers=headers, timeout=60)
    data = reply.json()
    if not quiet:
        print(f"HTTP {reply.status_code}, content-type {reply.headers.get('content-type')}")
        show("answer", data)
    return data


def question(card, device, addr, email="someone@example.com"):
    return {"message": {"messageId": str(uuid.uuid4()), "role": "ROLE_USER",
                        "parts": [{"text": f"Is this buyer part of a ring? email: {email}, card: {card}, "
                                           f"device: {device}, addr: {addr}"}]},
            "configuration": {"returnImmediately": True}}


def card():
    reply = httpx.get(f"{BASE}/.well-known/agent-card.json", timeout=30)
    print(f"GET {BASE}/.well-known/agent-card.json -> HTTP {reply.status_code}, content-type {reply.headers.get('content-type')}")
    show("the agent card, as served", reply.json())


def ask(card_token, device, addr):
    started = time.monotonic()
    sent = rpc("SendMessage", question(card_token, device, addr))
    task = sent["result"]["task"]
    states = [(0.0, task["status"]["state"])]
    while task["status"]["state"] in ("TASK_STATE_SUBMITTED", "TASK_STATE_WORKING"):
        time.sleep(0.05)
        task = rpc("GetTask", {"id": task["id"]}, quiet=True)["result"]
        if task["status"]["state"] != states[-1][1]:
            states.append((time.monotonic() - started, task["status"]["state"]))
    print("the task's states, as GetTask returned them (asked every 0.05 s):")
    for t, s in states:
        print(f"  {t:6.3f} s  {s}")
    print()
    rpc("GetTask", {"id": task["id"]})


def versions():
    for version in (None, "0.3", "9.9"):
        print(f"--- A2A-Version: {version or '(none sent)'}")
        rpc("SendMessage", question("card_000001", "dev_000001", "addr_000001"), version=version)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "card":
        card()
    elif command == "ask":
        ask(*sys.argv[2:5])
    elif command == "versions":
        versions()
    else:
        sys.exit(__doc__)
