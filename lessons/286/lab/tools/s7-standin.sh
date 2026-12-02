#!/bin/bash
# s7-standin.sh ag-payments|ag-mail GET|POST <path> [json]: talk to one of stage 7's stand-ins, from inside its container.
#   tools/s7-standin.sh ag-mail POST /mode '{"mode": "down", "seconds": 20}'
set -euo pipefail
cd "$(dirname "$0")/.."
service="$1"; method="$2"; path="$3"; body="${4:-}"
docker compose -f compose.agents.yaml exec -T "$service" python -c '
import sys, urllib.request
method, path, body = sys.argv[1], sys.argv[2], sys.argv[3]
request = urllib.request.Request("http://127.0.0.1:9000" + path, method=method,
                                 data=body.encode() if body else None,
                                 headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(request).read().decode())
' "$method" "$path" "$body"
