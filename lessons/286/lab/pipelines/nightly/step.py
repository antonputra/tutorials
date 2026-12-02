"""Run one of the nightly steps by hand:  python /pipelines/nightly/step.py extract|transform|load|check|cards <day> [shard]"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import steps  # noqa: E402

what, day = sys.argv[1], sys.argv[2]
t = time.time()
if what == "extract":
    steps.make_bucket()
    for shard in ([int(sys.argv[3])] if len(sys.argv) > 3 else range(len(steps.split.SHARDS))):
        steps.extract(day, shard)
elif what == "transform":
    steps.transform(day)
elif what == "load":
    steps.load(day, replace=len(sys.argv) > 3 and sys.argv[3] == "replace")
elif what == "check":
    steps.check(day)
elif what == "cards":
    print(steps.suspicious_cards(day))
steps.say(f"{what} {day}: {time.time() - t:.2f} s in all")
