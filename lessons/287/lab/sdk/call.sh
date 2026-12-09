#!/bin/sh
# call.sh <url> <method> [<name> ['<arguments as JSON>']]
#
# One MCP request with curl, the way revision 2026-07-28 asks for it over HTTP: one POST,
# with the revision and the method in the headers as well as in the body. There is no session.
#
#   sdk/call.sh http://127.0.0.1:8800/mcp tools/list
#   sdk/call.sh http://127.0.0.1:8800/mcp tools/call find_orders '{"email": "marcus.bell@example.com"}'
#   sdk/call.sh http://127.0.0.1:8800/mcp resources/read support://refund-policy
#
# TOKEN=<token> adds  Authorization: Bearer <token>.  It prints the answer's status line, its headers and its body.
# SHOW=1 prints the request too: its body first, then the lines curl sent (>) and the lines it got back (<).
set -u
url="$1"; method="$2"; name="${3:-}"; arguments="${4:-}"
meta='"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientInfo": {"name": "curl", "version": "0"}, "io.modelcontextprotocol/clientCapabilities": {}}'
case "$method" in
  resources/read) params="\"uri\": \"$name\", $meta" ;;
  tools/call|prompts/get) params="\"name\": \"$name\", \"arguments\": ${arguments:-{\}}, $meta" ;;
  *) params="$meta" ;;
esac
set -- -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
       -H 'MCP-Protocol-Version: 2026-07-28' -H "Mcp-Method: $method"
[ -n "$name" ] && set -- "$@" -H "Mcp-Name: $name"
[ -n "${TOKEN:-}" ] && set -- "$@" -H "Authorization: Bearer $TOKEN"
body="{\"jsonrpc\": \"2.0\", \"id\": 1, \"method\": \"$method\", \"params\": {$params}}"
if [ -n "${SHOW:-}" ]; then
  echo "the request's body: $body"
  curl -sS -v "$url" "$@" -d "$body" 2>&1 | grep -v -e '^\*' -e '^[{}] \[[0-9]* bytes data\]$'   # without curl's own notes about the connection
else
  curl -sS -i "$url" "$@" -d "$body"
fi
echo
