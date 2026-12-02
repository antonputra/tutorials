#!/bin/bash
# pay.sh <event> <seat> <email>: one buyer picks a seat and pays, then what the purchase left behind:
# the site's two answers, the card company's last line, the email company's count, and the order's row.
# It needs nothing but Docker: the buyer runs inside the app's first copy and goes through the load balancer.
#   tools/pay.sh 1 114 maya@example.com
set -euo pipefail
cd "$(dirname "$0")/.."
event="${1:?event}"; seat="${2:?seat}"; email="${3:?email}"
docker compose exec -T app1 python -c '
import http.cookiejar, json, sys, time, urllib.error, urllib.request
event, seat, email = sys.argv[1], int(sys.argv[2]), sys.argv[3]
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def post(path, body):
    print(f"POST {path}  {json.dumps(body)}")
    request = urllib.request.Request("http://lb:8080" + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
    start = time.time()
    try:
        reply = opener.open(request, timeout=10)
        status, reason, text = reply.status, reply.reason, reply.read().decode()
    except urllib.error.HTTPError as error:
        status, reason, text = error.code, error.reason, error.read().decode()
    print(f"   HTTP {status} {reason}, in {time.time() - start:.2f} s: {text}")
post(f"/events/{event}/hold", {"seat": seat})
post("/checkout", {"email": email})
' "$event" "$seat" "$email"
echo
echo "the card company's last line:  $(docker compose logs payments 2>&1 | grep charged | tail -1 | sed -E 's/^payments-1 +\| //')"
echo "the email company's count:     $(tools/standin.sh mail GET /stats)"
echo "the order in the database:"
docker compose exec -T db psql -U tickets -d tickets -X \
  -c "SELECT o.id AS order, o.email, o.status AS order_status, s.status AS seat_status FROM orders o JOIN seats s ON s.event_id = o.event_id AND s.seat_id = o.seat_id WHERE o.email = '$email' ORDER BY o.id DESC LIMIT 1" \
  | grep -vE '^\(|^$'
