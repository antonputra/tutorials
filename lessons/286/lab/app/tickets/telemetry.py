"""Seeing inside: numbers for Prometheus, and traces for the tracing tool. Loaded only when TELEMETRY=on.

Numbers: how many requests each route answered, and how long they took. Prometheus collects them from /metrics.
Traces: the path of one request through our own code and everything it called, sent to the tracing tool.
"""
import time
from contextlib import contextmanager

from opentelemetry import propagate, trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ALWAYS_ON, Decision, Sampler, SamplingResult, TraceIdRatioBased
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from . import config

REQUESTS = Counter("tickets_requests_total", "Requests the app answered", ["route", "status"])
SECONDS = Histogram(
    "tickets_request_seconds", "How long a request took", ["route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
SOLD = Counter("tickets_sold_total", "Tickets sold")


class PurchasesAndAFewLooks(Sampler):
    """Keep the trace of purchases (all of them, or the share TRACE_SHARE says), and of one seat-map view in a
    hundred. Keeping every trace of a big sale costs each copy a good part of its CPU."""

    def __init__(self) -> None:
        self.some = TraceIdRatioBased(0.01)
        self.purchases = ALWAYS_ON if config.TRACE_SHARE >= 1 else TraceIdRatioBased(config.TRACE_SHARE)

    def should_sample(self, parent_context, trace_id, name, kind=None, attributes=None, links=None, trace_state=None):
        if name.startswith("POST") or name.startswith("ticket job"):
            return self.purchases.should_sample(parent_context, trace_id, name, kind, attributes, links, trace_state)
        if name.startswith("GET /healthz") or name.startswith("GET /metrics"):
            return SamplingResult(Decision.DROP)
        return self.some.should_sample(parent_context, trace_id, name, kind, attributes, links, trace_state)

    def get_description(self) -> str:
        return "PurchasesAndAFewLooks"


def start_tracing(service: str) -> None:
    from opentelemetry.sdk.trace.sampling import ParentBased

    provider = TracerProvider(
        resource=Resource.create({"service.name": service, "service.instance.id": config.COPY}),
        sampler=ParentBased(PurchasesAndAFewLooks()),
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=config.TRACES_URL)))
    trace.set_tracer_provider(provider)
    PsycopgInstrumentor().instrument()       # every statement sent to the database becomes a span
    HTTPXClientInstrumentor().instrument()   # so does every call to the card and email companies


@contextmanager
def step(name: str):
    """One named step of a purchase, as a span in its trace."""
    with trace.get_tracer("tickets").start_as_current_span(name) as span:
        yield span


def carry() -> dict:
    """The trace's id, to send along with a queue job so the worker's part joins the same trace."""
    headers: dict = {}
    propagate.inject(headers)
    return headers


def pick_up(headers) -> object:
    return propagate.extract({k: str(v) for k, v in (headers or {}).items()})


def setup(app) -> None:
    from fastapi import Request, Response

    start_tracing(config.SERVICE)

    @app.middleware("http")
    async def measure(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        name = getattr(route, "path", "other")
        if name != "/metrics":
            REQUESTS.labels(name, str(response.status_code)).inc()
            SECONDS.labels(name).observe(time.perf_counter() - started)
        return response

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
