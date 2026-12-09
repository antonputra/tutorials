#!/bin/sh
# The older opening through the load balancer. initialize makes a session at one copy,
# and every later request carries the session's id to whichever copy is next in turn.
# It prints each answer's status line, the session's id, the copy that answered, and the first 160 characters of the body.
url=http://127.0.0.1:8800/mcp
send() {
  curl -sS -i "$url" -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
       -H 'Authorization: Bearer support-app-token' "$@" \
    | tr -d '\r' | grep -v -i '^date:\|^server:\|^content-length:\|^connection:\|^content-type:\|^$' | cut -c1-160
}
echo '# initialize'
opening=$(send -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"curl","version":"0"}}}')
echo "$opening"
session=$(echo "$opening" | grep -i '^mcp-session-id' | awk '{print $2}')
for n in 2 3 4; do
  echo
  echo "# tools/list, request $n, with the session's id"
  send -H "Mcp-Session-Id: $session" -H 'MCP-Protocol-Version: 2025-11-25' -d "{\"jsonrpc\":\"2.0\",\"id\":$n,\"method\":\"tools/list\"}"
done
