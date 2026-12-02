"""Stage 5, chapter 16: one promoter's question over all the years, asked of the shards and of the warehouse.

  python /pipelines/report.py [--runs 4] [--until 2026-11-21] [--explain] [--sizes]

The question: tickets sold and money taken, month by month, from the first order up to --until (New York time).
- The shards: the same query on each of the four, at the same time (one thread each), then the months added up here.
  Each shard is one CPU. Times are measured here, from the question sent to the last row read.
- The warehouse: one query to ClickHouse (one CPU). Its own log says the rows and bytes it read.
Both answers are compared month by month. --explain adds each shard's plan with the rows and buffers it read;
--sizes the size of the same orders on disk in both.
"""
import argparse
import hashlib
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import psycopg

sys.path.insert(0, "/pipelines")
sys.path.insert(0, "/pipelines/nightly")
import split  # noqa: E402
import steps  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--runs", type=int, default=4)
ap.add_argument("--until", default="2026-11-21")
ap.add_argument("--explain", action="store_true")
ap.add_argument("--sizes", action="store_true")
args = ap.parse_args()

PG = (f"SELECT to_char(date_trunc('month', o.created_at AT TIME ZONE 'America/New_York'), 'YYYY-MM') AS month, "
      f"count(*) AS tickets, sum(e.price_cents) AS cents "
      f"FROM orders o JOIN events e ON e.id = o.event_id "
      f"WHERE o.status = 'paid' AND o.created_at < '{args.until}'::timestamp AT TIME ZONE 'America/New_York' "
      f"GROUP BY 1 ORDER BY 1")
CH = (f"SELECT formatDateTime(toStartOfMonth(day), '%Y-%m') AS month, count() AS tickets, sum(amount_cents) AS cents "
      f"FROM warehouse.orders WHERE status = 'paid' AND day < '{args.until}' GROUP BY month ORDER BY month")


def one_shard(shard: int, sql: str) -> tuple[float, list]:
    with psycopg.connect(split.url(shard)) as conn:
        t = time.perf_counter()
        rows = conn.execute(sql).fetchall()
        return time.perf_counter() - t, rows


def ask_shards() -> tuple[float, list[float], dict]:
    t = time.perf_counter()
    with ThreadPoolExecutor(len(split.SHARDS)) as pool:
        parts = list(pool.map(lambda s: one_shard(s, PG), range(len(split.SHARDS))))
    months: dict[str, list[int]] = {}
    for _, rows in parts:
        for month, tickets, cents in rows:
            m = months.setdefault(month, [0, 0])
            m[0] += tickets
            m[1] += int(cents)
    return time.perf_counter() - t, [p[0] for p in parts], months


def ask_warehouse(tag: str) -> tuple[float, dict]:
    t = time.perf_counter()
    text = steps.ask(f"{CH} SETTINGS log_comment = '{tag}' FORMAT TSV")
    took = time.perf_counter() - t
    return took, {m: [int(a), int(b)] for m, a, b in (line.split("\t") for line in text.splitlines())}


def digest(months: dict) -> str:
    return hashlib.sha256("".join(f"{m},{a},{b}\n" for m, (a, b) in sorted(months.items())).encode()).hexdigest()[:16]


print(f"The question: tickets and money by month, every order before {args.until} (New York time).")
print(f"On the shards, each of the four at once:\n  {PG}")
print(f"On the warehouse:\n  {CH}\n")
run = time.strftime("%H%M%S")
pg_times, ch_times = [], []
for i in range(args.runs):
    took, each, pg_months = ask_shards()
    pg_times.append(took)
    print(f"run {i + 1}  shards: {took:6.3f} s  (each shard: {', '.join(f'{x:.3f}' for x in each)} s)")
    took, ch_months = ask_warehouse(f"s5-report-{run}-{i + 1}")
    ch_times.append(took)
    print(f"run {i + 1}  warehouse: {took:6.3f} s")
print(f"\nmedian of runs 2 to {args.runs}: shards {statistics.median(pg_times[1:]):.3f} s, "
      f"warehouse {statistics.median(ch_times[1:]):.3f} s (run 1: {pg_times[0]:.3f} s and {ch_times[0]:.3f} s)")

same = pg_months == ch_months
print(f"\nThe answers: {len(pg_months)} months from the shards, {len(ch_months)} from the warehouse; "
      f"the same, month by month: {'yes' if same else 'NO'}")
print(f"  shards    {digest(pg_months)}  {sum(v[0] for v in pg_months.values()):,} tickets, "
      f"${sum(v[1] for v in pg_months.values()) / 100:,.2f}")
print(f"  warehouse {digest(ch_months)}  {sum(v[0] for v in ch_months.values()):,} tickets, "
      f"${sum(v[1] for v in ch_months.values()) / 100:,.2f}")
print("  month     tickets        dollars")
for m in sorted(pg_months)[:3] + ["..."] + sorted(pg_months)[-3:]:
    print(f"  {m}" if m == "..." else f"  {m}  {pg_months[m][0]:>9,}  {pg_months[m][1] / 100:>14,.2f}")

steps.ask("SYSTEM FLUSH LOGS")
print("\nWhat the warehouse read, from its own log (system.query_log):")
print(steps.ask(
    f"SELECT log_comment AS run, query_duration_ms AS ms, read_rows, formatReadableSize(read_bytes) AS read, "
    f"formatReadableSize(memory_usage) AS memory FROM system.query_log WHERE type = 'QueryFinish' "
    f"AND log_comment LIKE 's5-report-{run}-%' ORDER BY event_time_microseconds FORMAT PrettyCompactMonoBlock"))
print(steps.ask("SELECT 'max_threads' AS setting, getSetting('max_threads') AS value FORMAT TSV"))

if args.explain:
    print("What each shard read (EXPLAIN (ANALYZE, BUFFERS), one more run; one buffer is 8 kB):")
    for shard in range(len(split.SHARDS)):
        with psycopg.connect(split.url(shard)) as conn:
            plan = [r[0] for r in conn.execute(f"EXPLAIN (ANALYZE, BUFFERS) {PG}").fetchall()]
            total = conn.execute("SELECT count(*) FROM orders").fetchone()[0]
        print(f"--- shard {shard} ({split.SHARDS[shard]}), {total:,} orders in its table")
        for line in plan:
            if any(k in line for k in ("Scan", "Buffers", "rows=", "Execution Time", "Workers", "Hash Join")):
                print("  " + line)

if args.sizes:
    print("\nThe same orders on disk:")
    tot = [0, 0, 0]
    for shard in range(len(split.SHARDS)):
        with psycopg.connect(split.url(shard)) as conn:
            rows, heap, idx, whole = conn.execute(
                "SELECT (SELECT count(*) FROM orders), pg_relation_size('orders'), pg_indexes_size('orders'), "
                "pg_total_relation_size('orders')").fetchone()
        tot = [tot[0] + rows, tot[1] + heap, tot[2] + whole]
        print(f"  shard {shard}: {rows:,} orders; the table {heap / 2**20:,.0f} MiB, its indexes {idx / 2**20:,.0f} MiB, "
              f"in all {whole / 2**20:,.0f} MiB")
    print(f"  the four shards: {tot[0]:,} orders; the tables {tot[1] / 2**20:,.0f} MiB, "
          f"with their indexes {tot[2] / 2**20:,.0f} MiB")
    print(steps.ask(
        "SELECT sum(rows) AS rows, formatReadableSize(sum(bytes_on_disk)) AS on_disk, "
        "formatReadableSize(sum(data_uncompressed_bytes)) AS uncompressed, count() AS parts "
        "FROM system.parts WHERE database = 'warehouse' AND table = 'orders' AND active FORMAT PrettyCompactMonoBlock"))
    print(steps.ask(
        "SELECT name AS column, type, formatReadableSize(data_compressed_bytes) AS on_disk, "
        "formatReadableSize(data_uncompressed_bytes) AS uncompressed, "
        "round(data_uncompressed_bytes / data_compressed_bytes, 1) AS ratio FROM system.columns "
        "WHERE database = 'warehouse' AND table = 'orders' ORDER BY data_compressed_bytes DESC "
        "FORMAT PrettyCompactMonoBlock"))
