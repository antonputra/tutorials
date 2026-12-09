"""An MCP server written by hand. Python's standard library only.

    python3 by_hand/server.py [--legacy]

It speaks MCP's stdio transport: it reads one JSON message per line on standard input and writes one per line
on standard output. Nothing else goes to standard output. Its notes go to standard error.
It offers the support API's four jobs as four tools, and it calls the API with a key of its own.

The protocol is revision 2026-07-28: no handshake and no session. Every request says which revision it speaks.
--legacy also answers the opening of the older revisions (initialize), for apps that still start with it.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("SUPPORT_API_URL", "http://127.0.0.1:8700")
KEY = os.environ.get("SUPPORT_API_KEY", "lab-key")
REVISION = "2026-07-28"
OLDER = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
META = "io.modelcontextprotocol/"
SERVER = {"name": "support-tools-by-hand", "version": "0.1.0"}

TOOLS = [
    {"name": "find_orders",
     "description": "Find every order made with this email address: the event, the seat, the status "
                    "(paid, failed or refunded), the amount in cents, when it was paid, and whether the ticket was sent.",
     "inputSchema": {"type": "object",
                     "properties": {"email": {"type": "string", "description": "The buyer's email address"}},
                     "required": ["email"]}},
    {"name": "resend_ticket",
     "description": "Send the ticket of a paid order again, to the email address on the order.",
     "inputSchema": {"type": "object",
                     "properties": {"order_id": {"type": "integer", "description": "The order's number"}},
                     "required": ["order_id"]}},
    {"name": "refund_order",
     "description": "Pay back an order to the buyer's card. Give the order's number, the amount in cents and the reason.",
     "inputSchema": {"type": "object",
                     "properties": {"order_id": {"type": "integer", "description": "The order's number"},
                                    "amount_cents": {"type": "integer", "description": "How much to pay back, in cents"},
                                    "reason": {"type": "string", "description": "Why the order is paid back"}},
                     "required": ["order_id", "amount_cents", "reason"]}},
    {"name": "search_help",
     "description": "Search the help articles for this question. Returns the three closest articles, each with a score.",
     "inputSchema": {"type": "object",
                     "properties": {"question": {"type": "string", "description": "The question, in plain words"}},
                     "required": ["question"]}},
]


def api(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """One call to the support API, with this server's own key."""
    request = urllib.request.Request(API + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as refused:
        return refused.code, json.load(refused)
    except urllib.error.URLError as down:
        return 0, {"error": f"the support API did not answer: {down.reason}"}


def run_tool(name: str, args: dict) -> tuple[int, dict]:
    if name == "find_orders":
        return api("GET", "/orders?email=" + urllib.parse.quote(args["email"]))
    if name == "resend_ticket":
        return api("POST", f"/orders/{args['order_id']}/resend-ticket", {})
    if name == "refund_order":
        return api("POST", f"/orders/{args['order_id']}/refund",
                   {"amount_cents": args["amount_cents"], "reason": args["reason"]})
    return api("GET", "/help/search?q=" + urllib.parse.quote(args["question"]))


def call(params: dict) -> dict | None:
    """tools/call. A tool that fails is still a result: the model reads the text and can try again."""
    tool = next((t for t in TOOLS if t["name"] == params.get("name")), None)
    if tool is None:
        return None
    args = params.get("arguments") or {}
    missing = [name for name in tool["inputSchema"]["required"] if name not in args]
    if missing:
        return {"content": [{"type": "text", "text": f"Missing argument: {', '.join(missing)}"}], "isError": True}
    status, body = run_tool(tool["name"], args)
    return {"content": [{"type": "text", "text": json.dumps(body)}], "isError": not 200 <= status < 300}


def handle(message: dict, legacy_allowed: bool, seen: dict) -> dict | None:
    """One message in, one message out. A message with no id is a notification: it gets no answer."""
    ident, method, params = message.get("id"), message.get("method"), message.get("params") or {}
    if ident is None:
        return None

    def result(body: dict) -> dict:
        return {"jsonrpc": "2.0", "id": ident, "result": body}

    def error(code: int, text: str, data: dict | None = None) -> dict:
        problem = {"code": code, "message": text} | ({"data": data} if data else {})
        return {"jsonrpc": "2.0", "id": ident, "error": problem}

    # The older revisions open with a handshake, and the connection remembers it.
    if method == "initialize" and legacy_allowed:
        asked = params.get("protocolVersion")
        seen["legacy"] = asked if asked in OLDER else OLDER[0]
        return result({"protocolVersion": seen["legacy"], "capabilities": {"tools": {}}, "serverInfo": SERVER})
    if seen.get("legacy"):
        if method == "ping":
            return result({})
        if method == "tools/list":
            return result({"tools": TOOLS})
        if method == "tools/call":
            done = call(params)
            return result(done) if done else error(-32602, f"Unknown tool: {params.get('name')}")
        return error(-32601, f"Method not found: {method}")

    # Revision 2026-07-28: no handshake. Every request carries the revision and what the client can do.
    meta = params.get("_meta") or {}
    for field in ("protocolVersion", "clientCapabilities"):
        if META + field not in meta:
            return error(-32602, f"Missing required _meta field: {META}{field}")
    if meta[META + "protocolVersion"] != REVISION:
        return error(-32022, "Unsupported protocol version",
                     {"supported": [REVISION], "requested": meta[META + "protocolVersion"]})
    if method == "server/discover":
        return result({"resultType": "complete", "supportedVersions": [REVISION], "capabilities": {"tools": {}},
                       "_meta": {META + "serverInfo": SERVER},
                       "instructions": "Tools for the support team of a ticket seller: orders, tickets, refunds, help articles.",
                       "ttlMs": 3600000, "cacheScope": "public"})
    if method == "tools/list":
        return result({"resultType": "complete", "tools": TOOLS, "ttlMs": 300000, "cacheScope": "public"})
    if method == "tools/call":
        done = call(params)
        return result({"resultType": "complete"} | done) if done else error(-32602, f"Unknown tool: {params.get('name')}")
    return error(-32601, f"Method not found: {method}")


def main():
    legacy_allowed = "--legacy" in sys.argv[1:]
    seen: dict = {}
    sys.stderr.write(f"{SERVER['name']}: reading MCP messages on standard input"
                     f"{' (older openings allowed)' if legacy_allowed else ''}\n")
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            reply = handle(message, legacy_allowed, seen) if isinstance(message, dict) else \
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
