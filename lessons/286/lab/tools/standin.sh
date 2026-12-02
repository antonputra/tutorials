#!/bin/bash
# standin.sh payments|mail GET|POST <path> [json]: talk to a stand-in from inside its own container.
#   tools/standin.sh mail GET /stats
#   tools/standin.sh mail POST /mode '{"mode": "down", "seconds": 60}'
set -euo pipefail
service="$1"; method="$2"; path="$3"; body="${4:-}"
docker compose exec -T "$service" python -c '
import sys, urllib.request
method, path, body = sys.argv[1], sys.argv[2], sys.argv[3]
request = urllib.request.Request("http://127.0.0.1:9000" + path, method=method,
                                 data=body.encode() if body else None,
                                 headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(request).read().decode())
' "$method" "$path" "$body"
