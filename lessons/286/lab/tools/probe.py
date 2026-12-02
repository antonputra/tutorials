#!/usr/bin/env python3
"""Is the site there? One request every 0.2 seconds, each on a new connection, for a number of seconds.

  tools/probe.py http://127.0.0.1:8080/healthz 30

Prints every answer that differs from the one before (time, status, which copy answered),
then a count of answers by status and by copy. Status 000 means no answer within one second.
"""
import collections
import sys
import time
import urllib.error
import urllib.request

url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/healthz"
seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 30
every = float(sys.argv[3]) if len(sys.argv) > 3 else 0.2

by_status = collections.Counter()
by_copy = collections.Counter()
last = None
end = time.time() + seconds
while time.time() < end:
    started = time.time()
    try:
        with urllib.request.urlopen(url, timeout=1) as reply:
            status, copy = str(reply.status), reply.headers.get("X-Served-By", "-")
            if "--version" in sys.argv:        # count answers by the app's version, not by copy
                import json
                copy = "version " + str(json.loads(reply.read()).get("version", "?"))
    except urllib.error.HTTPError as error:
        status, copy = str(error.code), error.headers.get("X-Served-By", "-")
    except Exception:
        status, copy = "000", "-"
    by_status[status] += 1
    by_copy[copy] += 1
    stamp = time.strftime("%H:%M:%S", time.localtime(started)) + f".{int(started % 1 * 1000):03d}"
    took = time.time() - started
    if (status, copy) != last and not (last and status == "200" and last[0] == "200" and "--all" not in sys.argv):
        print(f"{stamp}  {status}  {copy}  {took * 1000:.0f} ms", flush=True)
    elif "--all" in sys.argv:
        print(f"{stamp}  {status}  {copy}  {took * 1000:.0f} ms", flush=True)
    last = (status, copy)
    time.sleep(max(0, every - (time.time() - started)))
print("answers by status:", dict(sorted(by_status.items())))
print("answers by copy:", dict(sorted(by_copy.items())))
