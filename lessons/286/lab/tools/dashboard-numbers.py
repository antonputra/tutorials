#!/usr/bin/env python3
"""Print the answers that tools/dashboard-numbers.sh got from Prometheus, one line per panel."""
import json
import sys

lines = [json.loads(line)["data"]["result"] for line in sys.stdin if line.strip().startswith("{")]


def one(result, digits=0):
    return f"{float(result[0]['value'][1]):,.{digits}f}" if result else "no data"


slowest = {x["metric"].get("route", "?"): float(x["value"][1]) for x in lines[0]}
rate = {x["metric"].get("route", "?"): float(x["value"][1]) for x in lines[1]}
print("  requests a second, and how long the slowest 5% of them take, by kind:")
for route in sorted(rate, key=lambda r: -rate[r]):
    if rate[route] < 0.5 or route == "/healthz":
        continue
    slow = slowest.get(route, float("nan"))
    took = f"{slow * 1000:8.0f} ms" if slow == slow else "       ?"
    print(f"    {route:28s} {rate[route]:8.0f} a second   {took}")
print(f"  tickets sold a second: {one(lines[2])}    errors a second: {one(lines[3], 1)}    copies of the app that answer: {one(lines[4])}")
print(f"  database: rows read a second {one(lines[5])}, busy connections {one(lines[6])}    cache: answers a second {one(lines[7])}    queue: jobs waiting {one(lines[8])}")
