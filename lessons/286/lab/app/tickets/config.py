"""Every setting of the app is an environment variable, so each step of the lab changes one switch."""
import os
import socket


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


# Which version of the app this is. The image is built with it.
VERSION = env("APP_VERSION", "dev")

# Which copy of the app this is. Every answer carries it in the X-Served-By header.
COPY = env("COPY_NAME", socket.gethostname())

# The database: the one place every copy shares.
DATABASE_URL = env("DATABASE_URL", "postgresql://tickets:tickets@127.0.0.1:5432/tickets")
DB_POOL = int(env("DB_POOL", "10"))
# A read replica: a copy of the database that answers the read-only pages. Empty: the main database answers them.
REPLICA_URL = env("REPLICA_URL")
# Shards: several databases, each with the seats and the orders of its own events. Empty: one database has all.
SHARD_URLS = [url.strip() for url in env("SHARD_URLS").split(",") if url.strip()]
TIMEZONE = env("TIMEZONE", "America/New_York")    # the story is set in the United States

# Where a buyer's cart lives: in this copy's memory, or in the database.
CART_STORE = env("CART_STORE", "memory")            # memory | db
HOLD_SECONDS = int(env("HOLD_SECONDS", "120"))

# The cache for the seat map. Empty: every seat map is read from the database.
CACHE_URL = env("CACHE_URL")
SEATMAP_TTL = int(env("SEATMAP_TTL", "2"))

# How the ticket is made: inside the purchase request, or as a job on the queue.
TICKETS = env("TICKETS", "inline")                  # inline | queue
QUEUE_URL = env("QUEUE_URL", "amqp://guest:guest@queue/")

# Who else hears about a sale: nobody, a second queue, or the event log.
SALES_FEED = env("SALES_FEED", "off")               # off | queue | log
LOG_SERVERS = env("LOG_SERVERS", "log:9092")

# The two outside services. In the lab they are stand-ins.
PAYMENTS_URL = env("PAYMENTS_URL", "http://127.0.0.1:9001")
MAIL_URL = env("MAIL_URL", "http://127.0.0.1:9002")
MAIL_TIMEOUT = float(env("MAIL_TIMEOUT", "5"))
IDEMPOTENT_MAIL = env("IDEMPOTENT_MAIL", "off")     # off | on

# A business rule: tickets per buyer for one event.
PURCHASE_LIMIT = int(env("PURCHASE_LIMIT", "4"))

# Numbers for Prometheus and traces for the tracing tool. Off until the last step.
TELEMETRY = env("TELEMETRY", "off")                 # off | on
SERVICE = env("SERVICE_NAME", "tickets-app")
TRACES_URL = env("TRACES_URL", "http://jaeger:4318/v1/traces")
TRACE_SHARE = float(env("TRACE_SHARE", "1"))      # the share of purchases whose trace is kept
