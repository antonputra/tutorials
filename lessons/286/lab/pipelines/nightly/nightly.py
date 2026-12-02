"""The nightly job as a plain script: what a team writes first, before a scheduler.

  python /pipelines/nightly/nightly.py [--day 2026-11-24]      (default: yesterday, New York time)

Run every night by a timer (cron: "0 2 * * * python nightly.py >> nightly.log 2>&1"). It takes the shards one at a
time: extract that shard's orders of the day, transform them, load them into the warehouse; then it checks the day.
It has no retries, it does not remember what it already loaded, and it tells nobody anything: what it prints goes
to its log file.
"""
import argparse
import datetime as dt
import os
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import steps  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--day", default=str(dt.datetime.now(ZoneInfo("America/New_York")).date() - dt.timedelta(days=1)))
args = ap.parse_args()

steps.say(f"nightly job for {args.day}: start")
steps.make_bucket()
for shard in range(len(steps.split.SHARDS)):
    steps.extract(args.day, shard)
    steps.transform(args.day, [shard])
    steps.load(args.day, [shard])
ok = steps.check(args.day)
steps.say(f"nightly job for {args.day}: end")
sys.exit(0 if ok else 1)
