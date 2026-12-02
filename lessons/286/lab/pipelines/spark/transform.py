"""Stage 5: the nightly transform as a Spark job. The same work as nightly/steps.py's transform, on a cluster.

  spark-submit --master spark://p-spark-master:7077 /pipelines/spark/transform.py <day>

It reads the day's extract from the file store (s3a://lake/extract/day=<day>/: shard=0.csv ... shard=3.csv and
events.csv), joins each order with its event (the price, the name, the venue), and writes the result back as Parquet:
transformed-spark/day=<day>/orders/ and .../cards/ (one line per card: tickets, accounts, events). ClickHouse loads
it from there. At the end it prints where the time went, stage by stage, from Spark's own monitoring API.
"""
import json
import sys
import time
import urllib.request

started = time.time()
from pyspark.sql import SparkSession, functions as F  # noqa: E402

day = sys.argv[1]
base = "s3a://lake"
spark = (
    SparkSession.builder.appName(f"nightly-transform-{day}")
    .config("spark.hadoop.fs.s3a.endpoint", "http://p-files:8333")
    .config("spark.hadoop.fs.s3a.endpoint.region", "us-east-1")
    .config("spark.hadoop.fs.s3a.path.style.access", "true")
    .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
    .config("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.AnonymousAWSCredentialsProvider")
    .getOrCreate()
)
ready = time.time()
sc = spark.sparkContext
print(f"[job] {time.strftime('%H:%M:%S')} session ready after {ready - started:.1f} s; "
      f"executors: {sc._jsc.sc().getExecutorMemoryStatus().size() - 1}, default parallelism {sc.defaultParallelism}",
      flush=True)

schema = ("id LONG, event_id INT, seat_id INT, email STRING, status STRING, created_at STRING, paid_at STRING, "
          "card STRING, device STRING, addr STRING")
sc.setJobDescription("read the extract's header")
orders = (spark.read.csv(f"{base}/extract/day={day}/shard=*.csv", header=True, schema=schema)
          .withColumn("shard", F.regexp_extract(F.col("_metadata.file_path"), r"shard=(\d+)", 1).cast("int")))
events = spark.read.csv(f"{base}/extract/day={day}/events.csv", header=True,
                        schema="id INT, name STRING, venue STRING, price_cents INT")
print(f"[job] the extract: {orders.rdd.getNumPartitions()} input partitions; "
      f"spark.sql.shuffle.partitions = {spark.conf.get('spark.sql.shuffle.partitions')}, "
      f"adaptive = {spark.conf.get('spark.sql.adaptive.enabled')}", flush=True)

out = (orders.join(F.broadcast(events), orders.event_id == events.id)
       .select(orders.id, "event_id", F.col("name").alias("event_name"), "venue", "seat_id", "email", "status",
               F.col("price_cents").alias("amount_cents"),
               F.to_timestamp("created_at").alias("created_at"), F.to_timestamp("paid_at").alias("paid_at"),
               F.lit(day).cast("date").alias("day"), "card", "device", "addr", "shard"))
sc.setJobDescription("orders: read the extract, join the events, write Parquet")
out.write.mode("overwrite").parquet(f"{base}/transformed-spark/day={day}/orders")
t_orders = time.time()

cards = (out.where((F.col("status") == "paid") & F.col("card").isNotNull())
         .groupBy("card")
         .agg(F.count("*").alias("tickets"), F.countDistinct("email").alias("accounts"),
              F.countDistinct("event_id").alias("events"), F.min("created_at").alias("first_at"),
              F.max("created_at").alias("last_at"))
         .withColumn("day", F.lit(day).cast("date"))
         .select("day", "card", "tickets", "accounts", "events", "first_at", "last_at"))
sc.setJobDescription("cards: read the extract again, group by card, write Parquet")
cards.write.mode("overwrite").parquet(f"{base}/transformed-spark/day={day}/cards")
done = time.time()
print(f"[job] {time.strftime('%H:%M:%S')} orders written {t_orders - ready:.1f} s after the session was ready, "
      f"cards {done - t_orders:.1f} s after that", flush=True)

# Where the time went, from the driver's own monitoring API (it lives only while the job runs).
app = sc.applicationId
with urllib.request.urlopen(f"http://localhost:4040/api/v1/applications/{app}/stages?status=complete") as r:
    stages = json.load(r)
print("[job] stage  tasks  wall s  task time s  input MB  shuffle write MB  name")
for s in sorted(stages, key=lambda s: s["stageId"]):
    wall = (time.mktime(time.strptime(s["completionTime"][:19], "%Y-%m-%dT%H:%M:%S"))
            - time.mktime(time.strptime(s["submissionTime"][:19], "%Y-%m-%dT%H:%M:%S")))
    print(f"[job] {s['stageId']:>5}  {s['numTasks']:>5}  {wall:>6.0f}  {s['executorRunTime'] / 1000:>11.1f}  "
          f"{s['inputBytes'] / 1e6:>8.1f}  {s['shuffleWriteBytes'] / 1e6:>16.1f}  {(s.get('description') or s['name'])[:60]}")
with urllib.request.urlopen(f"http://localhost:4040/api/v1/applications/{app}/executors") as r:
    for e in json.load(r):
        if e["id"] != "driver":
            print(f"[job] executor {e['id']} on {e['hostPort'].split(':')[0]}: {e['totalTasks']} tasks, "
                  f"{e['totalDuration'] / 1000:.1f} s of task time, {e['totalCores']} core")
spark.stop()
print(f"[job] {time.strftime('%H:%M:%S')} total {time.time() - started:.1f} s from the job's first line "
      f"(start {ready - started:.1f} s, work {done - ready:.1f} s, stop {time.time() - done:.1f} s)", flush=True)
