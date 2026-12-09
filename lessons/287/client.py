"""A client written by hand, to watch the wire. Python's standard library only.

    python3 client.py [--legacy | --more] [--only NAME,NAME] -- python3 server.py

It starts the server as a child process and sends it requests on its standard input, one JSON message per line.
It prints every line that goes in (→) and every line that comes out (←), unchanged.

The requests are the ones the video shows in section 05: what the server is, which tools it has, two calls,
and the ways a request can be wrong. --only picks some of them by name. --legacy opens the way the older
revisions did, with initialize. --more asks for resources and prompts, which the full lab's SDK server offers.
"""
import json
import subprocess
import sys

REVISION = "2026-07-28"
META = {"io.modelcontextprotocol/protocolVersion": REVISION,
        "io.modelcontextprotocol/clientInfo": {"name": "client-by-hand", "version": "0.1.0"},
        "io.modelcontextprotocol/clientCapabilities": {}}


def modern() -> list[tuple[str, dict]]:
    def request(ident, method, params=None, meta=META):
        return {"jsonrpc": "2.0", "id": ident, "method": method, "params": (params or {}) | {"_meta": meta}}

    dana = "dana.whitfield@example.com"
    refund = {"name": "refund_order", "arguments": {"order_id": 48219, "amount_cents": 4500, "reason": "charged twice"}}
    return [
        ("discover", request(1, "server/discover")),
        ("list", request(2, "tools/list")),
        ("find", request(3, "tools/call", {"name": "find_orders", "arguments": {"email": dana}})),
        ("refund", request(4, "tools/call", refund)),
        ("refund-again", request(5, "tools/call", refund)),
        ("missing-argument", request(6, "tools/call", {"name": "refund_order", "arguments": {"order_id": 48213}})),
        ("unknown-tool", request(7, "tools/call", {"name": "delete_order", "arguments": {"order_id": 48213}})),
        ("unknown-method", request(8, "orders/delete")),
        ("older-revision", request(9, "tools/list", meta=META | {"io.modelcontextprotocol/protocolVersion": "2025-11-25"})),
        ("no-meta", {"jsonrpc": "2.0", "id": 10, "method": "tools/list"}),
        ("old-opening", {"jsonrpc": "2.0", "id": 11, "method": "initialize",
                         "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                    "clientInfo": {"name": "client-by-hand", "version": "0.1.0"}}}),
        ("notification", {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 4}}),
        ("not-json", "this is not JSON"),
    ]


def more() -> list[tuple[str, dict]]:
    """Requests for a server that also offers resources and prompts (the one in sdk/ does)."""
    def request(ident, method, params=None):
        return {"jsonrpc": "2.0", "id": ident, "method": method, "params": (params or {}) | {"_meta": META}}

    return [
        ("resources-list", request(21, "resources/list")),
        ("resource-read", request(22, "resources/read", {"uri": "support://refund-policy"})),
        ("prompts-list", request(23, "prompts/list")),
        ("prompt-get", request(24, "prompts/get", {"name": "charged_twice",
                                                   "arguments": {"email": "dana.whitfield@example.com"}})),
    ]


def legacy() -> list[tuple[str, dict]]:
    return [
        ("initialize", {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                        "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                   "clientInfo": {"name": "client-by-hand", "version": "0.1.0"}}}),
        ("initialized", {"jsonrpc": "2.0", "method": "notifications/initialized"}),
        ("list", {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ("find", {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                  "params": {"name": "find_orders", "arguments": {"email": "marcus.bell@example.com"}}}),
        ("ping", {"jsonrpc": "2.0", "id": 4, "method": "ping"}),
    ]


def main():
    sys.stdout.reconfigure(line_buffering=True)  # each line at once, so it lands in order beside the server's notes
    args = sys.argv[1:]
    if "--" not in args:
        sys.exit(__doc__)
    options, command = args[:args.index("--")], args[args.index("--") + 1:]
    steps = legacy() if "--legacy" in options else more() if "--more" in options else modern()
    if "--only" in options:
        wanted = options[options.index("--only") + 1].split(",")
        steps = [step for step in steps if step[0] in wanted]
    server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for name, message in steps:
        line = message if isinstance(message, str) else json.dumps(message)
        print(f"# {name}")
        print("→ " + line)
        server.stdin.write(line + "\n")
        server.stdin.flush()
        if isinstance(message, dict) and "id" not in message:
            print("  (a notification: no answer is expected, and none came)" if answer(server, 0.25) is None else "  AN ANSWER CAME")
        else:
            got = answer(server, 3)
            print("← " + got if got is not None else "  (no answer within 3 seconds)")
        print()
    server.stdin.close()
    print(f"# the client closed the server's standard input; the server ended with exit code {server.wait(timeout=5)}")


def answer(server, seconds: float):
    """The server's next line, or None if it writes nothing in that time."""
    import select
    ready, _, _ = select.select([server.stdout], [], [], seconds)
    return server.stdout.readline().rstrip("\n") if ready else None


if __name__ == "__main__":
    main()
