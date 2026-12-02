#!/usr/bin/env python3
"""Show one trace from the tracing tool as a tree: each step, which program did it, and how long it took.

  tools/trace.py                      the newest trace of a purchase
  tools/trace.py --slowest            the slowest purchase of the last 20 minutes
  tools/trace.py --minutes 5          look back 5 minutes (20 by default)
  tools/trace.py --longer-than 2      only purchases that took more than 2 seconds
  tools/trace.py <trace id>
"""
import collections
import datetime
import json
import sys
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:16686/api/v3"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=120) as reply:
        return json.load(reply)


def spans_of(answer):
    """Flatten the tool's answer into spans that know their program."""
    out = []
    for resource in answer.get("result", {}).get("resourceSpans", []):
        program = next((a["value"].get("stringValue") for a in resource["resource"]["attributes"]
                        if a["key"] == "service.name"), "?")
        for scope in resource.get("scopeSpans", []):
            for s in scope.get("spans", []):
                s["program"] = program
                s["start"] = int(s["startTimeUnixNano"])
                s["end"] = int(s["endTimeUnixNano"])
                s["tags"] = {a["key"]: next(iter(a["value"].values())) for a in s.get("attributes", [])}
                out.append(s)
    return out


args = sys.argv[1:]
minutes = int(args[args.index("--minutes") + 1]) if "--minutes" in args else 20
longer = args[args.index("--longer-than") + 1] if "--longer-than" in args else None
ids = [a for a in args if not a.startswith("--") and not a.replace(".", "").isdigit()]
if ids:
    spans = spans_of(get("/traces/" + ids[0]))
else:
    now = datetime.datetime.now(datetime.timezone.utc)
    asked = {
        "query.service_name": "tickets-app",
        "query.operation_name": "POST /checkout",
        "query.start_time_min": (now - datetime.timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "query.start_time_max": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "query.num_traces": 60,
    }
    if longer:
        asked["query.duration_min"] = f"{longer}s"
    query = urllib.parse.urlencode(asked)
    found = collections.defaultdict(list)
    for s in spans_of(get("/traces?" + query)):
        found[s["traceId"]].append(s)
    if not found:
        sys.exit("no trace of a purchase yet")

    def length(t):
        return max(s["end"] for s in t) - min(s["start"] for s in t)

    lengths = sorted(length(t) / 1e6 for t in found.values())
    pick = "slowest" if "--slowest" in args else "newest"
    spans = max(found.values(), key=length if pick == "slowest" else (lambda t: min(s["start"] for s in t)))
    print(f"{len(found)} traces of a purchase in the last {minutes} minutes"
          + (f" that took more than {longer} seconds; " if longer else "; ") +
          f"the middle one took {lengths[len(lengths) // 2]:.0f} ms, the slowest {lengths[-1]:.0f} ms. This is the {pick}:")
    spans = spans_of(get("/traces/" + spans[0]["traceId"]))     # the whole trace, the worker's part included

start = min(s["start"] for s in spans)
by_id = {s["spanId"]: s for s in spans}
children = collections.defaultdict(list)
roots = []
for s in spans:
    parent = s.get("parentSpanId")
    (children[parent] if parent in by_id else roots).append(s)


def name_of(s, depth):
    t = s["tags"]
    statement = t.get("db.statement") or t.get("db.query.text")
    if statement:
        return " ".join(str(statement).split())[:88]
    url = t.get("http.url") or t.get("url.full")
    if url and depth:
        return f"{t.get('http.method') or t.get('http.request.method') or ''} {url}".strip()
    return s["name"]


def show(s, depth):
    print(f"{(s['start'] - start) / 1e6:9.1f} ms  {(s['end'] - s['start']) / 1e6:9.1f} ms  {s['program']:15s} {'  ' * depth}{name_of(s, depth)}")
    for child in sorted(children[s["spanId"]], key=lambda c: c["start"]):
        show(child, depth + 1)


programs = sorted({s["program"] for s in spans})
print(f"trace {spans[0]['traceId']}: {len(spans)} steps by {len(programs)} programs ({', '.join(programs)}), "
      f"{(max(s['end'] for s in spans) - start) / 1e6:.1f} ms from the first to the last")
print(f"{'starts at':>12}  {'takes':>12}  {'program':15s} step")
for root in sorted(roots, key=lambda r: r["start"]):
    show(root, 0)
