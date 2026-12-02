#!/usr/bin/env python3
"""Stage 6: what the site did, second by second, while requests keep arriving.

  tools/s6-watch.py <seconds> <url> [<url>...] [--every 0.2] [--patience 60]

Every 0.2 seconds one request goes to each URL, on a new connection and on a thread of its own, so a request
that waits does not hold back the next one: requests pile up the way buyers do. A request waits at most
--patience seconds. Then one line per second for each URL:

  asked     requests that started in that second
  answered  answers that arrived in that second, by status
  waiting   requests started and not yet answered at the end of that second
  slowest   the longest time an answer that arrived in that second had waited

Status 000 means no answer within the patience (or the connection failed). Times are the Mac's clock.
"""
import argparse
import collections
import threading
import time
import urllib.error
import urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("seconds", type=float)
ap.add_argument("urls", nargs="+")
ap.add_argument("--every", type=float, default=0.2)
ap.add_argument("--patience", type=float, default=60)
args = ap.parse_args()

results = []          # (url, started, ended, status)
lock = threading.Lock()


def ask(url: str) -> None:
    started = time.time()
    try:
        with urllib.request.urlopen(url, timeout=args.patience) as reply:
            reply.read()
            status = str(reply.status)
    except urllib.error.HTTPError as error:
        status = str(error.code)
    except Exception:
        status = "000"
    with lock:
        results.append((url, started, time.time(), status))


def stamp(t: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t))


threads = []
begin = time.time()
end = begin + args.seconds
tick = begin
while tick < end:
    for url in args.urls:
        th = threading.Thread(target=ask, args=(url,), daemon=True)
        th.start()
        threads.append(th)
    tick += args.every
    time.sleep(max(0, tick - time.time()))
for th in threads:
    th.join(args.patience + 5)

first = int(begin)
last = int(max(r[2] for r in results)) if results else first
for url in args.urls:
    rows = [r for r in results if r[0] == url]
    print(f"\n{url}")
    print(f"{'second':8}  {'asked':>5}  {'answered':<22}  {'waiting':>7}  {'slowest':>8}")
    for s in range(first, last + 1):
        asked = sum(1 for r in rows if int(r[1]) == s)
        done = [r for r in rows if int(r[2]) == s]
        by = collections.Counter(r[3] for r in done)
        waiting = sum(1 for r in rows if r[1] < s + 1 <= r[2])
        slowest = max((r[2] - r[1] for r in done), default=0)
        answered = " ".join(f"{k}:{v}" for k, v in sorted(by.items())) or "-"
        print(f"{stamp(s):8}  {asked:>5}  {answered:<22}  {waiting:>7}  {slowest:>7.2f}s")
    by = collections.Counter(r[3] for r in rows)
    waits = sorted(r[2] - r[1] for r in rows)
    print(f"requests: {len(rows)}; answers by status: {dict(sorted(by.items()))}; "
          f"median wait {waits[len(waits) // 2]:.3f} s; longest {waits[-1]:.2f} s")
