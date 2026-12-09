# MCP Servers: Try It Yourself

You can find tutorial [here](https://youtu.be/CeVqBxt8oGg).

This is the exercise for my video about MCP servers, and why not just use the API. You call the support API from the video with curl, then write an MCP server for it by hand, in plain Python, and send it the two questions an app asks: what can you do, and do this. Then the API renames a field, and you fix it in one line, in one place. In the video, I wrote the server by hand. Here, you write one yourself, because theory alone is not enough. It takes about 15 minutes. The page with the expected output of every step is https://antonputra.com/exercises/mcp-servers/.

You need Git, Python 3.9 or newer, and curl. The API, the server and the client use only Python's standard library, so there's nothing to install. You need no model, no account and no key of your own. You work in two terminals, both in this folder: Terminal on a Mac, your shell on Linux, and on Windows a WSL terminal, such as Ubuntu. The API listens on 127.0.0.1:8700.

The folder has the video's code: the support API in `api`, the MCP server I wrote by hand in `server.py`, and `client.py`, which plays the app. You write `my_server.py`. The full lab, with all five breaks from the video, is in the `lab` folder next to this file, and on https://antonputra.com/labs/mcp-servers/.

## 1. Start the API

In terminal 1:

```bash
python3 api/support_api.py
```

Leave it running. It prints one line for each request, and every start begins with the same orders.

## 2. Call the API

In terminal 2, call it with no key, then with the API's key, `lab-key`:

```bash
curl -i 'http://127.0.0.1:8700/orders?email=dana.whitfield@example.com'
curl -sS -H 'Authorization: Bearer lab-key' 'http://127.0.0.1:8700/orders?email=dana.whitfield@example.com' | python3 -m json.tool
```

The first call gets `401 Unauthorized`. The second brings Dana's two paid orders, 48213 and 48219, for the same seat, 1412, at 4500 cents, $45.00, each. Pay the second one back, then send the same call again:

```bash
curl -i -X POST -H 'Authorization: Bearer lab-key' -H 'Content-Type: application/json' -d '{"amount_cents": 4500, "reason": "charged twice"}' http://127.0.0.1:8700/orders/48219/refund
curl -i -X POST -H 'Authorization: Bearer lab-key' -H 'Content-Type: application/json' -d '{"amount_cents": 4500, "reason": "charged twice"}' http://127.0.0.1:8700/orders/48219/refund
```

The first gets `200 OK` and the refund `re_48219`. The second gets `409 Conflict`: the order is refunded, not paid.

## 3. Question one: what can you do?

An app starts the server and writes one JSON message per line to its standard input, and the server writes one answer per line to its standard output. Version 1 of your server answers `tools/list` with the four tools of `server.py`, and anything else with error `-32601`:

```bash
cat > my_server.py <<'EOF'
"""My MCP server, version 1. It answers question one: tools/list."""
import json
import sys

# The four tools' descriptions come from the video's server, server.py.
from server import TOOLS

print("my-server: reading MCP messages on standard input", file=sys.stderr)

for line in sys.stdin:  # one message per line
    message = json.loads(line)
    if "id" not in message:
        continue  # a notification: it gets no answer

    answer = {"jsonrpc": "2.0", "id": message["id"]}  # the same id as the question
    method = message["method"]

    if method == "tools/list":  # question one: what can you do?
        answer["result"] = {"resultType": "complete", "tools": TOOLS,
                            "ttlMs": 300000, "cacheScope": "public"}
    else:
        answer["error"] = {"code": -32601, "message": "Method not found: " + method}

    print(json.dumps(answer), flush=True)  # one answer per line, on standard output
EOF
```

`client.py` plays the app: it starts your server, sends it messages, and prints every line that goes in (`→`) and comes out (`←`):

```bash
python3 client.py --only list,find -- python3 my_server.py
```

The four tools come back, each with a name, a description and an input schema, and the call gets `Method not found: tools/call`.

## 4. Question two: do this

Order 48219 is paid back already, so start the API again: Ctrl+C in terminal 1, then `python3 api/support_api.py`. Version 2 adds `tools/call`. An unknown tool gets error `-32602`, and a known one runs `run_tool` from `server.py`, one HTTP call to the API:

```bash
cat > my_server.py <<'EOF'
"""My MCP server, version 2. It answers both questions: tools/list and tools/call."""
import json
import sys

# The four tools' descriptions and the calls to the API come from the video's server, server.py.
from server import TOOLS, run_tool

NAMES = [tool["name"] for tool in TOOLS]  # find_orders, resend_ticket, refund_order, search_help

print("my-server: reading MCP messages on standard input", file=sys.stderr)

for line in sys.stdin:  # one message per line
    message = json.loads(line)
    if "id" not in message:
        continue  # a notification: it gets no answer

    answer = {"jsonrpc": "2.0", "id": message["id"]}  # the same id as the question
    method = message["method"]
    params = message.get("params", {})

    if method == "tools/list":  # question one: what can you do?
        answer["result"] = {"resultType": "complete", "tools": TOOLS,
                            "ttlMs": 300000, "cacheScope": "public"}
    elif method == "tools/call":  # question two: do this
        name = params["name"]
        if name not in NAMES:
            answer["error"] = {"code": -32602, "message": "Unknown tool: " + name}
        else:
            status, body = run_tool(name, params["arguments"])  # one HTTP call to the API
            answer["result"] = {"resultType": "complete",
                                "content": [{"type": "text", "text": json.dumps(body)}],
                                "isError": not 200 <= status < 300}
    else:
        answer["error"] = {"code": -32601, "message": "Method not found: " + method}

    print(json.dumps(answer), flush=True)  # one answer per line, on standard output
EOF
```

```bash
python3 client.py --only list,find,refund,refund-again,unknown-tool -- python3 my_server.py
```

Dana's orders come back as text, and the refund is paid, `re_48219`, with `"isError": false`. The same refund again has `"isError": true`, with the API's own sentence inside: the model reads it. `delete_order` gets `-32602`, an error of the protocol, for the app. Terminal 1 shows the three HTTP calls your server made, with its own key.

## 5. The API renames a field

The API's team renames `amount_cents` to `amount`. Ctrl+C in terminal 1, and start the API with the new name:

```bash
python3 api/support_api.py --amount-field amount
```

In terminal 2, the old name is refused, by the API and through your server:

```bash
curl -i -X POST -H 'Authorization: Bearer lab-key' -H 'Content-Type: application/json' -d '{"amount_cents": 4500, "reason": "charged twice"}' http://127.0.0.1:8700/orders/48219/refund
python3 client.py --only refund -- python3 my_server.py
```

The API answers `422` and `missing field: amount`, and your server's answer has `"isError": true`. The call to the API lives in one place, line 74 of `server.py`. Change it in an editor, or with `sed`, which keeps the old file as `server.py.bak`, and send the refund again:

```bash
sed -i.bak '74s/"amount_cents": args/"amount": args/' server.py
diff server.py.bak server.py
python3 client.py --only refund -- python3 my_server.py
```

The refund is paid: `re_48219`, `"isError": false`. The app, `client.py`, never changed.

## Extra: what the video's server adds

```bash
python3 client.py --only discover,older-revision,no-meta,old-opening -- python3 server.py
```

`server/discover` says who the server is. An older revision of the protocol gets `-32022`, and a request with no `_meta`, the older opening `initialize` among them, gets `-32602`.

## 6. Clean up

Press Ctrl+C in terminal 1 to stop the API. Then you can delete the `tutorials` folder: nothing else was installed.

| Your server gets | The API answers | Your server answers |
|---|---|---|
| `tools/list` | nothing, it isn't called | the four tools |
| a refund of order 48219 | `200 OK` | `re_48219`, `"isError": false` |
| the same refund again | `409 Conflict` | the order is refunded, not paid, `"isError": true` |
| a call to `delete_order` | nothing, it isn't called | error `-32602`, unknown tool |
| the refund, after the API's rename | `422` | missing field: amount, `"isError": true` |
| the same, after line 74 | `200 OK` | `re_48219`, `"isError": false` |
